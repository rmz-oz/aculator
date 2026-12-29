"""An exam's own cover pages, read by Claude (cover.py). Claude itself is never called here."""

import io
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import anthropic
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from . import agent, cover, support
from .models import Assessment, ScanSession
from .test_department import DepartmentOverviewTests

PNG = "data:image/png;base64,AAAA"


def claude_reads(marks=("12", "7,5"), name="Defne Aksoy", number="2023 0011", total="", maxima=(20, 9), sure=(True, True), stop="end_turn"):
    parts = [{"part": part, "max": maximum, "mark": mark, "sure": s, "other": "" if s else "3", "box": [1, 2, 30, 40]}
             for part, maximum, mark, s in zip(("A", "B1", "C"), maxima, marks, sure, strict=False)]
    text = json.dumps({"name": name, "student_number": number, "parts": parts, "written_total": total})
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])


@override_settings(CLAUDE_API_KEY="test")
class CoverTests(TestCase):
    setUpTestData = classmethod(DepartmentOverviewTests.setUpTestData.__func__)

    def setUp(self):
        cache.clear()
        self.final = Assessment.objects.get(offering=self.weak_offering, name="Final")
        self.client.force_login(self.teacher)
        self.client.post(reverse("scan_start", args=[self.final.pk]), {"covers": "1"})
        self.session = ScanSession.objects.get()
        self.phone = self.client_class()
        patcher = patch("anthropic.Anthropic")
        self.create = patcher.start().return_value.beta.messages.create
        self.addCleanup(patcher.stop)

    def url(self, name):
        return reverse(name, args=[self.session.token])

    def photo(self, reply=None, photo="data:image/jpeg;base64,/9j/"):
        self.create.return_value = reply or claude_reads()
        return self.phone.post(self.url("scan_cover_read"), json.dumps({"photo": photo, "width": 900, "height": 1200}), content_type="application/json")

    def send(self, found):
        return self.phone.post(self.url("scan_sheet_post"), json.dumps({
            "student": found["number"], "name": found["name"], "scores": [p["mark"] for p in found["parts"]], "total": found["total"],
            "confidence": [*[p["confidence"] for p in found["parts"]], 0.99], "crops": [PNG, ""],
        }), content_type="application/json")

    def book(self):
        return load_workbook(io.BytesIO(self.client.get(self.url("scan_export")).content))

    def test_a_paper_goes_from_the_photo_to_excel(self):
        self.assertTrue(self.session.covers)
        self.assertContains(self.phone.get(self.url("scan_phone")), "scan-cover")
        found = self.photo(claude_reads(sure=(True, False), total="21")).json()
        self.assertEqual([p["mark"] for p in found["parts"]], [12, 7.5])
        self.assertEqual(self.send(found).json(), {"ok": True, "already": False})
        self.assertEqual(self.send(found).json(), {"ok": True, "already": True})
        self.session.refresh_from_db()
        self.assertEqual((self.session.parts, self.session.question_max), (["A", "B1"], [20, 9]))
        board = self.client.get(self.url("scan_board"))
        self.assertContains(board, "<th>B1 ")
        self.assertNotContains(board, "scan-import")
        row = self.client.get(self.url("scan_rows")).json()["rows"][0]
        self.assertEqual((row["student"], row["name"], row["scores"], row["total"]), ("20230011", "Defne Aksoy", [12, 7.5], 21))
        book = self.book()
        marks, form = book.worksheets[:2]
        self.assertEqual([c.value for c in marks[8]], ["Student number", "First name", "Last name", "Final", "Attendance (%)", "Average so far", "Letter grade", "Note", "Please check"])
        row = next(r for r in marks.iter_rows(min_row=9) if r[0].value == "20230011")
        self.assertEqual([c.value for c in row[:3]] + [row[8].value], ["20230011", "Defne", "Aksoy", "B1"])
        self.assertEqual(marks.max_row, 8 + 1 + self.weak_offering.enrollments.count())  # the class is there too
        # The exam's column adds up the questions on the second sheet.
        self.assertEqual((book.active.title, form.title, marks["D4"].value), ("Marks", "Final", 29))
        self.assertRegex(row[3].value, r"^='Final'!F\d+$")
        line = form[int(row[3].value.split("F")[-1])]  # a row per student, the questions across
        self.assertEqual([c.value for c in line[:5]], ["20230011", "Defne", "Aksoy", 12, 7.5])
        self.assertEqual([c.value for c in form[4][2:6]], ["LO x QUESTION", "A", "B1", "Total"])
        self.client.post(self.url("scan_edit"), json.dumps({"student": "20230011", "question": 1, "value": 8.5}), content_type="application/json")
        row = next(r for r in self.book().active.iter_rows(min_row=9) if r[0].value == "20230011")
        self.assertIsNone(row[8].value)
        # A preview shows the results too: they are in the file, not only the formulas.
        shown = load_workbook(io.BytesIO(self.client.get(self.url("scan_export")).content), data_only=True).active
        self.assertEqual(next(r for r in shown.iter_rows(min_row=9, values_only=True) if r[0] == "20230011")[3], 20.5)
        self.assertEqual(self.client.get(reverse("exam_workbook", args=[self.final.pk])).status_code, 200)

    def test_a_misread_number_and_name_are_corrected(self):
        for number in ("1", "21"):
            self.send(self.photo(claude_reads(name="Solutions", number=number)).json())

        def who(student, number, name):
            answer = self.client.post(self.url("scan_who"), json.dumps({"student": student, "number": number, "name": name}), content_type="application/json")
            return answer.status_code, answer.json()

        self.assertEqual(who("1", "2023 0011", " Defne  Aksoy "), (200, {"ok": True, "student": "20230011", "number": "20230011", "name": "Defne Aksoy", "in_class": False}))
        self.assertEqual(who("21", "20230011", "Solutions"), (409, {"problem": "20230011 is already in the table."}))
        self.assertEqual(who("21", "weak0", "Solutions")[1]["in_class"], True)  # the class list says the name
        self.assertEqual(who("weak0", "", "")[1]["student"], "Paper 1")
        self.assertEqual(who("Paper 1", "", "")[1]["student"], "Paper 1")
        self.assertEqual(sorted(self.session.sheets.values_list("student_number", "name")), [("20230011", "Defne Aksoy"), ("Paper 1", "")])
        self.assertEqual(self.client.post(self.url("scan_who"), json.dumps({"student": "nobody", "number": "1", "name": ""}), content_type="application/json").status_code, 400)

    def test_ada_sees_the_marks_and_why_they_are_marked_but_no_name(self):
        self.send(self.photo(claude_reads(marks=("12", "13"), number="20230011")).json())
        at = self.url("scan_board")
        seen, papers = support.on_page(at, self.teacher)
        self.assertEqual(papers, {"PAPER_1": ("20230011", "Defne Aksoy")})
        self.assertEqual(seen["to_check"], [{"paper": "PAPER_1", "question": "B1", "mark": 13, "max": 9, "why": "above the maximum"}])
        self.assertEqual([q["mean"] for q in seen["questions"]], [12, None])
        self.assertEqual(support.on_page(at, self.head), (None, {}))
        reply = {"answer": "B1 of PAPER_1 is 13 of 9.", "says": "PAPER_1", "show": "", "changes": [], "message": {"subject": "", "body": ""}}
        with patch.object(agent, "_claude", return_value=reply) as claude:
            answer = self.client.post(reverse("calendar_ask"), {"question": "Defne Aksoy'un B1'i neden isaretli?", "at": at}).json()
        self.assertEqual(answer["text"], "B1 of Defne Aksoy is 13 of 9.")
        self.assertNotIn("message", answer)
        sent = claude.call_args.args[1]
        self.assertIn("above the maximum", sent)
        for secret in ("Defne", "Aksoy", "20230011"):
            self.assertNotIn(secret, sent)

    def test_papers_without_a_name_each_get_a_row_and_text_is_never_a_formula(self):
        for name in ("", "", "=1+1"):
            self.assertFalse(self.send(self.photo(claude_reads(name=name, number="")).json()).json()["already"])
        found = [(c.value, c.data_type) for c in self.book().active["B"][5:] if c.value]
        self.assertEqual([f for f in found if f[0] in ("=1+1", "Paper 1", "Paper 2")], [("=1+1", "s"), ("Paper 1", "s"), ("Paper 2", "s")])

    def test_photos_that_cannot_be_used(self):
        self.assertEqual(self.photo(claude_reads(marks=())).json(), {"error": "no_table"})
        self.assertEqual(self.photo().status_code, 200)
        self.assertEqual(self.photo(claude_reads(maxima=(20, 10))).status_code, 409)
        self.assertEqual(self.photo(photo="data:text/html;base64,AAAA").status_code, 400)
        with self.assertLogs("grading.cover", "WARNING"):
            self.assertEqual(self.photo(claude_reads(stop="refusal")).status_code, 503)
            self.create.side_effect = anthropic.AnthropicError("no connection")
            self.assertEqual(self.photo().status_code, 503)

    def test_limits_and_other_sessions(self):
        with patch.object(cover, "PER_SESSION", 1):
            self.assertEqual([self.photo().status_code for _ in range(2)], [200, 429])
        ScanSession.objects.update(covers=False)
        self.assertEqual(self.photo().status_code, 404)
        ScanSession.objects.update(covers=True, created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(self.photo().status_code, 404)

    @override_settings(CLAUDE_API_KEY="")
    def test_without_a_key_it_is_not_offered(self):
        self.assertContains(self.client.get(reverse("scan_start", args=[self.final.pk])), 'name="questions"')
        self.assertEqual(self.photo().status_code, 503)
        self.create.assert_not_called()

    def test_the_page_opens_with_the_code_and_keeps_the_table(self):
        start = reverse("scan_start", args=[self.final.pk])
        page = self.client.get(start, follow=True)
        self.assertRedirects(page, self.url("scan_board"))  # today's table, not a new one
        self.assertContains(page, "<svg")
        for gone in ('name="questions"', "Print the cover sheets", self.url("scan_phone")):
            self.assertNotContains(page, gone)
        self.client.post(start)
        self.assertEqual(ScanSession.objects.count(), 2)
        ScanSession.objects.update(created_at=timezone.now() - timedelta(hours=13))
        self.client.get(start)
        self.assertEqual(ScanSession.objects.count(), 3)

    @override_settings(PHONE_BASE_URL="http://192.168.1.20:8020")
    def test_the_code_points_at_the_computer_not_at_localhost(self):
        answer = self.client.post(reverse("scan_connect", args=[self.final.pk])).json()
        self.assertTrue(answer["phone"].startswith("http://192.168.1.20:8020/s/"))

    def test_marks(self):
        self.assertEqual([cover.points(t) for t in ("12", " 7,5 ", "7.0", "", "x", "1e3", "-2")], [12, 7.5, 7, None, None, None, None])
