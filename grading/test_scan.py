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

    def approve(self, approved=True):
        return self.client.post(reverse("scan_approve", args=[self.session.token]), json.dumps({"student": "weak0", "approved": approved}), content_type="application/json").status_code

    def test_a_row_is_approved_once_its_marks_can_be_right(self):
        self.post_sheet(self.client_class(), scores=(35, 51))
        most = self.session.question_max
        self.assertEqual(self.approve(), 200)
        self.assertEqual(ScanSheet.objects.get().edited, [0, 1, 2])
        self.assertTrue(self.client.get(reverse("scan_rows", args=[self.session.token])).json()["rows"][0]["approved"])
        self.assertEqual(self.approve(False), 200)
        self.assertEqual(ScanSheet.objects.get().edited, [])
        self.approve()
        self.client.post(reverse("scan_edit", args=[self.session.token]), json.dumps({"student": "weak0", "question": 0, "value": most[0] + 1}), content_type="application/json")
        self.assertEqual(ScanSheet.objects.get().edited, [0, 1])
        self.assertEqual(self.approve(), 409)

    def test_labels_six_to_a_page(self):
        page = self.client.get(reverse("scan_sheets", args=[self.session.token]) + "?strips=1")
        self.assertContains(page, 'class="label-strip"', count=6)
        self.assertContains(page, 'class="page labels"', count=1)
        self.assertContains(page, 'class="segno"', count=12)


    def test_stage_sends_only_what_changed(self):
        page = self.client.get(reverse("scan_stage", args=[self.session.token]))
        self.assertContains(page, 'class="segno"', count=1)
        url = reverse("scan_stage_data", args=[self.session.token])
        self.assertEqual(self.client.get(url).json()["sheets"], [])
        phone = self.client_class()
        self.post_sheet(phone)
        data = self.client.get(url).json()
        self.assertEqual([(s["sum"], s["total"], s["sure"]) for s in data["sheets"]], [(86, 86, [True, False, True])])
        self.assertEqual(self.client.get(url, {"seen": data["seal"]}).json(), {"seal": data["seal"]})
        self.post_sheet(phone, student="weak1")
        more = self.client.get(url, {"seen": data["seal"], "has": data["sheets"][0]["id"]}).json()
        self.assertEqual([s["crops"] is None for s in more["sheets"]], [True, False])

    def test_forecast_is_what_the_import_then_saves(self):
        from .models import Grade
        from .scan_insight import forecast
        from .services import scores_with_evidence_by_enrollment

        Grade.objects.filter(assessment=self.final, enrollment__student__username="weak0").delete()
        self.post_sheet(self.client_class(), scores=(30, 45))
        sheets = list(self.session.sheets.all())
        before = Grade.objects.count()
        told = {po["code"]: po["after"] for po in forecast(self.session, sheets)["pos"]}
        self.assertEqual(Grade.objects.count(), before)
        enrollment = self.weak_offering.enrollments.get(student__username="weak0")
        Grade.objects.create(enrollment=enrollment, assessment=self.final, score=75)
        _los, pos, _n, counts = scores_with_evidence_by_enrollment([enrollment])[enrollment.pk]
        for code, after in told.items():
            self.assertEqual(after, round(float(pos[code]), 1) if counts.get(code, 0) >= 2 else None)

    def test_questions_need_enough_sheets_to_judge(self):
        from .scan_insight import questions

        def sheet(*scores):
            return ScanSheet(session=self.session, scores=list(scores))

        few = questions(self.session, [sheet(10, 30), sheet(20, 40)])
        self.assertEqual([(q["mean"], q["separates"]) for q in few], [(38, None), (58, None)])
        self.assertEqual([few[0][k] for k in ("points", "least", "most", "full", "low")], [15, 10, 20, 0, 1])
        wrong = questions(self.session, [sheet(10, 74), sheet(None, 40)])  # 74 of 60 and an empty box are readings to check
        self.assertEqual([(q["points"], q["read"]) for q in wrong], [(10, 1), (40, 1)])
        together = questions(self.session, [sheet(i, i * 2) for i in range(20)])
        self.assertEqual(together[0]["separates"], 1.0)
        apart = questions(self.session, [sheet(i, 40 - i) for i in range(20)])
        self.assertEqual(apart[0]["note"], "separates")
        self.assertIsNone(questions(self.session, [sheet(5, i) for i in range(20)])[0]["separates"])


class TrainingDataTests(TestCase):
    def test_labels_skip_what_the_box_may_not_hold(self):
        from .management.commands.scan_training_data import labels_for

        self.assertEqual(labels_for(14, 2), [1, 4])
        self.assertEqual(labels_for(7, 2), [None, 7])
        self.assertEqual(labels_for(85, 3), [None, 8, 5])
        self.assertEqual(labels_for(None, 2), [None, None])
        self.assertEqual(labels_for(120, 2), [None, None])
