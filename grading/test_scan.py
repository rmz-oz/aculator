import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Assessment, ScanSession, ScanSheet
from .scan import parse_question_max, qr_text, strip_layout
from .test_department import DepartmentOverviewTests


class LayoutTests(TestCase):
    def test_questions_parse(self):
        self.assertEqual(parse_question_max("15, 17; 16 18"), [15, 17, 16, 18])
        for bad in ("", "a, b", "0", "100", ",".join(["5"] * 11)):
            with self.assertRaises(ValueError):
                parse_question_max(bad)

    def test_boxes_stay_between_the_codes(self):
        layout = strip_layout(10)
        left, right = layout["qr"]
        boxes = [b for g in layout["groups"] for b in g["boxes"]]
        self.assertEqual(len(layout["groups"]), 11)
        self.assertTrue(all(left[0] + left[2] < x and x + w < right[0] for x, _, w, _ in boxes))
        self.assertTrue(layout["groups"][-1]["total"])


class ScanFlowTests(TestCase):
    setUpTestData = classmethod(DepartmentOverviewTests.setUpTestData.__func__)

    def setUp(self):
        self.final = Assessment.objects.get(offering=self.weak_offering, name="Final")
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("scan_start", args=[self.final.pk]), {"questions": "40, 60"})
        self.session = ScanSession.objects.get()
        self.assertRedirects(response, reverse("scan_board", args=[self.session.token]))

    def post_sheet(self, client, student="weak0", scores=(35, 51), confidence=(0.99, 0.5, 0.95), total=86):
        return client.post(reverse("scan_sheet_post", args=[self.session.token]), json.dumps({
            "student": student, "scores": list(scores), "confidence": list(confidence), "total": total,
            "crops": ["data:image/png;base64,AAAA"] * 3,
        }), content_type="application/json")

    def test_phone_needs_no_login_and_sheets_carry_codes(self):
        phone = self.client_class(enforce_csrf_checks=False)
        page = phone.get(reverse("scan_phone", args=[self.session.token]))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "weak0")
        self.assertNotContains(page, "okay0")
        sheets = self.client.get(reverse("scan_sheets", args=[self.session.token]))
        self.assertContains(sheets, '<p class="who">weak0</p>')
        self.assertContains(sheets, 'class="segno"', count=12)
        self.assertEqual(qr_text(self.final, "weak0", 2, "L"), f"ACU1:{self.final.pk}:2:L:weak0")

    def test_sheet_from_phone_shows_on_board_and_exports(self):
        phone = self.client_class()
        self.assertEqual(self.post_sheet(phone).status_code, 200)
        self.assertEqual(self.post_sheet(phone, student="okay0").status_code, 404)
        self.assertEqual(self.post_sheet(phone, scores=(35,)).status_code, 400)
        self.assertEqual(self.post_sheet(phone, scores=(35, 120)).status_code, 400)
        rows = self.client.get(reverse("scan_rows", args=[self.session.token])).json()["rows"]
        self.assertEqual([(r["student"], r["scores"]) for r in rows], [("weak0", [35, 51])])
        self.client.post(reverse("scan_edit", args=[self.session.token]),
                         json.dumps({"student": "weak0", "question": 1, "value": 50}), content_type="application/json")
        sheet = ScanSheet.objects.get()
        self.assertEqual((sheet.scores, sheet.edited), ([35, 50], [1]))
        csv = self.client.get(reverse("scan_export", args=[self.session.token])).content.decode("utf-8")
        self.assertTrue(csv.startswith("\ufeffstudent_number;"))
        self.assertIn("weak0;", csv)
        self.assertIn(";85;86;written total differs", csv)

    def test_other_staff_and_old_links_are_closed(self):
        other = get_user_model().objects.create_user("other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("scan_board", args=[self.session.token])).status_code, 404)
        self.assertEqual(self.client.get(reverse("scan_start", args=[self.final.pk])).status_code, 404)
        ScanSession.objects.update(created_at=timezone.now() - timedelta(days=2))
        self.assertEqual(self.client_class().get(reverse("scan_phone", args=[self.session.token])).status_code, 404)

    def test_import_page_links_to_scanning(self):
        page = self.client.get(reverse("grade_import", args=[self.final.pk]))
        self.assertContains(page, reverse("scan_start", args=[self.final.pk]))

    def test_a_read_sheet_stays_until_read_again(self):
        phone = self.client_class()
        self.post_sheet(phone)
        self.assertTrue(self.post_sheet(phone, scores=(1, 2)).json()["already"])
        self.assertEqual(ScanSheet.objects.get().scores, [35, 51])
        data = self.client.get(reverse("scan_rows", args=[self.session.token])).json()
        self.assertEqual((data["enrolled"], data["missing"]), (6, [f"weak{i}" for i in range(1, 6)]))
        self.client.post(reverse("scan_reread", args=[self.session.token]), json.dumps({"student": "weak0"}),
                         content_type="application/json")
        self.assertFalse(self.post_sheet(phone, scores=(1, 2)).json()["already"])
        self.assertEqual(ScanSheet.objects.get().scores, [1, 2])

    def test_labels_six_to_a_page(self):
        page = self.client.get(reverse("scan_sheets", args=[self.session.token]) + "?strips=1")
        self.assertContains(page, 'class="label-strip"', count=6)
        self.assertContains(page, 'class="page labels"', count=1)
        self.assertContains(page, 'class="segno"', count=12)


class TrainingDataTests(TestCase):
    def test_labels_skip_what_the_box_may_not_hold(self):
        from .management.commands.scan_training_data import labels_for

        self.assertEqual(labels_for(14, 2), [1, 4])
        self.assertEqual(labels_for(7, 2), [None, 7])
        self.assertEqual(labels_for(85, 3), [None, 8, 5])
        self.assertEqual(labels_for(None, 2), [None, None])
        self.assertEqual(labels_for(120, 2), [None, None])
