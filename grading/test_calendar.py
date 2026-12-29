"""The calendar page: its board, its files, and what its assistant may do (board.py, agent.py, calendar_views.py, gradebook.py)."""

import json
from datetime import date, timedelta
from io import BytesIO, StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import signing
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from openpyxl import load_workbook

from . import agent
from .access import INSTRUCTOR
from .board import board
from .demo import DEMO_INSTRUCTOR, DEMO_STUDENT, ensure_demo_plans
from .gradebook import workbook
from .late_marks import remind
from .models import Assessment, CourseFile, CourseOffering, Grade, PlanItem

MONDAY = date(2026, 12, 28)
CHANGE = {"do": "", "id": "", "course": "", "kind": "", "title": "", "title_tr": "", "date": "", "page": ""}


def says(**answer):
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(answer))])


def wish(answer="Ready.", *changes):
    return says(answer=answer, says="OK", show="", changes=[{**CHANGE, **change} for change in changes])


@override_settings(CLAUDE_API_KEY="test")
class CalendarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("demo_data", "--clean", students=40, stdout=StringIO())
        ensure_demo_plans()
        # Somebody else teaches CSE311 and CSE321 here, so that there are courses that are not Doruk's.
        other = get_user_model().objects.create_user("other", first_name="Other")
        other.groups.add(Group.objects.get(name=INSTRUCTOR))
        doruk = get_user_model().objects.get(username=DEMO_INSTRUCTOR)
        for offering in CourseOffering.objects.filter(course__code__in=("CSE311", "CSE321"), term__year=2026, term__season="fall"):
            offering.instructors.remove(doruk)
            offering.instructors.add(other)
        cls.esin, cls.doruk, cls.other = (get_user_model().objects.get(username=n) for n in (DEMO_STUDENT, DEMO_INSTRUCTOR, "other"))
        cls.eda, cls.ml, cls.software = (CourseOffering.objects.get(course__code=c, term__year=2026, term__season="fall") for c in ("CSE331", "CSE433", "CSE311"))
        cls.homework = PlanItem.objects.create(offering=cls.eda, kind="homework", title="Assignment 4", title_tr="Ödev 4", date=MONDAY + timedelta(days=8))

    def setUp(self):
        cache.clear()
        english = translation.override("en")
        english.__enter__()
        self.addCleanup(english.__exit__, None, None, None)
        self.client.force_login(self.doruk)
        today = patch("django.utils.timezone.localdate", return_value=MONDAY)
        today.start()
        self.addCleanup(today.stop)

    def post(self, name, *args, **values):
        return self.client.post(reverse(name, args=args), values)

    def upload(self, name="plan.pdf", data=b"%PDF-1.4 x", kind="syllabus", offering=None):
        return self.post("file_upload", (offering or self.eda).pk, file=SimpleUploadedFile(name, data), kind=kind)

    def test_board_of_the_instructor(self):
        found = board(self.doruk, MONDAY)
        self.assertEqual((found["start"], found["today"], found["teaches"]), ("2026-09-21", "2026-12-28", True))
        self.assertEqual([c["code"] for c in found["courses"]], ["CSE 331", "CSE 433"])
        first = found["courses"][0]["students"][0]
        self.assertTrue(first["name"].startswith("Esin"))
        self.assertGreater(first["mean"], 90)
        self.assertIn(f"/{self.esin.pk}/", first["url"])
        self.assertTrue(any(t["do"] == "upload" for t in found["tasks"]))

    def test_board_of_the_student(self):
        found = board(self.esin, MONDAY)
        self.assertEqual(len(found["courses"]), 10)
        self.assertFalse(found["teaches"])
        self.assertTrue(all("students" not in c for c in found["courses"]))
        self.assertEqual(next(c for c in found["courses"] if c["code"] == "CSE 331")["mean"], 93)

    def test_page_opens_on_the_calendar_and_the_skills_stay(self):
        for user in (self.doruk, self.esin):
            self.client.force_login(user)
            self.assertContains(self.client.get("/"), 'id="board-data"')
            self.assertContains(self.client.get("/?view=skills", follow=True), "My outcomes" if user == self.esin else "Class outcomes")

    def test_syllabus_days_come_and_go_with_the_file(self):
        self.assertIn("plan.pdf", self.upload().content.decode())
        file = CourseFile.objects.get()
        days = [{"kind": kind, "week": 1, "date": day, "given": "", "title": title, "title_tr": ""} for kind, day, title in (
            ("lecture", "2026-10-06", "Introduction"), ("exam", "2026-12-22", "Midterm 2"), ("lecture", "2026-12-22", "Midterm 2"),
            ("homework", "2020-01-01", "Another year"), ("homework", "not a day", "Broken"))]
        with patch("anthropic.Anthropic") as client:
            client.return_value.beta.messages.create.return_value = says(days=days)
            found = self.post("file_read", file.pk).json()["days"]
        self.assertEqual([d["title"] for d in found], ["Introduction", "Midterm 2"])
        self.assertEqual(self.eda.plan.count(), 1)  # nothing before the click
        for _again in range(2):
            self.assertEqual(self.client.post(reverse("file_days", args=[file.pk]), {"day": ["0", "1", "99"]}).status_code, 200)
        self.assertEqual(self.eda.plan.count(), 3)
        self.post("file_delete", file.pk)
        self.assertEqual(list(self.eda.plan.all()), [self.homework])

    def test_claude_down_keeps_the_file(self):
        self.upload()
        with patch("grading.agent._claude", return_value=None):
            self.assertEqual(self.post("file_read", CourseFile.objects.get().pk).status_code, 503)
        self.assertEqual(CourseFile.objects.count(), 1)

    def test_wrong_files_are_refused(self):
        for name, data, kind in (("a.exe", b"MZ", "material"), ("a.pdf", b"<html>", "syllabus"), ("a.docx", b"not a zip", "material"),
                                 ("a.txt", b"plan", "syllabus"), ("a.pdf", b"%PDF-", "other"), ("a.svg", b"<svg onload=x>", "material")):
            with self.subTest(name=name, kind=kind):
                self.assertEqual(self.upload(name, data, kind).status_code, 400)
        self.assertEqual(self.upload(offering=self.software).status_code, 404)
        self.assertFalse(CourseFile.objects.exists())

    def test_a_picture_of_the_plan_is_read_as_a_picture(self):
        self.upload("plan.jpg", b"\xff\xd8\xff\xe0")
        with patch("anthropic.Anthropic") as client:
            create = client.return_value.beta.messages.create
            create.return_value = says(days=[{"kind": "exam", "week": 0, "date": "2026-12-22", "given": "", "title": "Midterm 2", "title_tr": ""}])
            self.assertEqual(len(self.post("file_read", CourseFile.objects.get().pk).json()["days"]), 1)
        block = create.call_args.kwargs["messages"][0]["content"][0]
        self.assertEqual((block["type"], block["source"]["media_type"]), ("image", "image/jpeg"))

    def test_iphone_photo_becomes_a_jpeg(self):
        import pillow_heif
        from PIL import Image

        photo = BytesIO()
        pillow_heif.from_pillow(Image.new("RGB", (3000, 1500), "white")).save(photo)
        reply = self.post("picture", file=SimpleUploadedFile("a.heic", photo.getvalue()))
        self.assertEqual((reply.status_code, reply["Content-Type"]), (200, "image/jpeg"))
        self.assertEqual(Image.open(BytesIO(reply.content)).size, (2400, 1200))
        self.assertEqual(self.post("picture", file=SimpleUploadedFile("a.heic", b"not a photo")).status_code, 400)
        self.client.force_login(self.esin)
        self.assertEqual(self.post("picture", file=SimpleUploadedFile("a.heic", photo.getvalue())).status_code, 200)
        self.client.logout()
        self.assertEqual(self.post("picture", file=SimpleUploadedFile("a.heic", photo.getvalue())).status_code, 302)

    def look(self, user, name="a.jpg", data=b"\xff\xd8\xff\xe0", **values):
        self.client.force_login(user)
        with patch("anthropic.Anthropic") as client:
            create = client.return_value.beta.messages.create
            create.return_value = says(answer="PERSON, look at 68.1.\n\nBegin here.", says="Trees", language="tr")
            reply = self.post("calendar_look", **({"file": SimpleUploadedFile(name, data)} if name else {}), **values)
        return reply, create.call_args and create.call_args.kwargs["messages"][0]["content"]

    def test_student_asks_about_a_photo(self):
        reply, sent = self.look(self.esin, wish="explain")
        self.assertEqual(reply.json(), {"text": "Esin, look at 68,1.\nBegin here.", "says": "Trees"})
        self.assertEqual((sent[0]["type"], sent[0]["source"]["media_type"]), ("image", "image/jpeg"))
        self.assertIn("a student", sent[1]["text"])
        self.assertNotIn("Esin", sent[1]["text"])
        self.assertFalse(CourseFile.objects.exists())
        self.assertEqual(self.look(self.esin, "a.jpg", b"MZ", wish="explain")[0].status_code, 400)
        self.assertEqual(self.look(self.esin, "a.docx", b"PK", wish="explain")[0].status_code, 400)
        self.assertEqual(self.look(self.esin, None, question="Hello")[0].status_code, 404)

    def test_head_asks_about_a_document_and_the_department(self):
        head = get_user_model().objects.get(username="demo_head")
        reply, sent = self.look(head, "plan.pdf", b"%PDF-1.4", wish="outcomes")
        self.assertEqual((reply.status_code, sent[0]["type"]), (200, "document"))
        self.assertIn('"measures": {"CSE', sent[1]["text"])
        self.assertIn('"code": "PO1", "description": "Know mathematics, science and engineering', sent[1]["text"])
        for student in (self.esin, self.doruk):
            self.assertNotIn(student.first_name, sent[1]["text"])
        reply, sent = self.look(head, None, question="Why is PO5 low?")
        self.assertEqual((reply.status_code, len(sent)), (200, 1))
        self.assertContains(self.client.get(reverse("home") + "?view=skills"), 'class="skills desk"')
        with override_settings(CLAUDE_API_KEY=""):
            self.assertNotContains(self.client.get(reverse("home") + "?view=skills"), 'class="skills desk"')

    def test_head_has_the_calendar_of_every_course_and_works_in_their_own(self):
        head = get_user_model().objects.get(username="demo_head")
        with patch("grading.board.overview", return_value={"rows": [{"below": True}, {"below": False}], "target": 70}):
            found = board(head, MONDAY)
        self.assertEqual([c["short"] for c in found["courses"] if c["own"]], ["311", "321"])
        code = {c["id"]: c for c in found["courses"]}
        self.assertTrue({"331", "412", "411"} <= {code[i["course"]]["short"] for i in found["items"]})
        self.assertFalse([i for i in found["items"] if i["kind"] == "lecture" and not code[i["course"]]["own"]])
        self.assertFalse([task for task in found["tasks"] if "ATA" in task["text"] or "331" in task["text"]])  # not theirs to do
        work = next(w for c in found["courses"] if c["short"] == "321" for w in c["work"] if w["name"] == "Midterm II")
        remind(Assessment.objects.get(pk=work["id"]), head)
        self.assertEqual(board(self.other, MONDAY)["tasks"][0]["text"], "Ahmet is waiting for the CSE 321 Midterm II marks")
        self.assertNotIn("waiting", str(board(head, MONDAY)["tasks"]))
        self.assertIn("/?view=skills", [task.get("url") for task in found["tasks"]])
        self.client.force_login(head)
        self.assertContains(self.client.get("/"), 'id="board-data"')
        for course, status in (("311", 200), ("331", 404)):
            pk = next(c["id"] for c in found["courses"] if c["short"] == course)
            with patch("grading.calendar_views.timezone.localdate", return_value=MONDAY):
                sent = self.client.post(reverse("calendar_add"), {"course": pk, "kind": "homework", "date": "2026-12-30", "title": "Read"})
            self.assertEqual(sent.status_code, status)

    def test_students_do_not_see_solutions(self):
        self.upload("a.pdf", kind="material")
        self.upload("b.pdf", kind="solution")
        files = {f.name: reverse("course_file", args=[f.pk]) for f in CourseFile.objects.all()}
        self.client.force_login(self.esin)
        self.assertEqual([f["name"] for c in board(self.esin, MONDAY)["courses"] for f in c["files"]], ["a.pdf"])
        page = self.client.get(files["a.pdf"])
        self.assertEqual((page.status_code, page["X-Content-Type-Options"]), (200, "nosniff"))
        self.assertEqual(self.client.get(files["b.pdf"]).status_code, 404)

    def test_form_and_drag(self):
        self.post("calendar_add", course=self.ml.pk, kind="exam", date="2027-01-11", title=" Final  exam ")
        item = self.ml.plan.get()
        self.assertEqual(item.title, "Final exam")
        self.post("calendar_item", item.pk, date="2027-01-12")
        item.refresh_from_db()
        self.assertEqual(item.date, date(2027, 1, 12))
        self.assertEqual(self.post("calendar_item", item.pk, date="2031-01-12").status_code, 400)
        self.assertEqual(self.post("calendar_add", course=self.software.pk, kind="exam", date="2027-01-11", title="x").status_code, 404)

    def talk(self, answer, question="Move it"):
        with patch("anthropic.Anthropic") as client:
            create = client.return_value.beta.messages.create
            create.return_value = answer
            found = self.post("calendar_ask", question=question).json()
        return found, json.dumps(create.call_args.kwargs, ensure_ascii=False)

    def test_a_wish_waits_for_the_click(self):
        found, _sent = self.talk(wish("Ready.", {"do": "move", "id": str(self.homework.pk), "date": "2026-12-29"}))
        self.homework.refresh_from_db()
        self.assertEqual(self.homework.date, date(2027, 1, 5))
        token = found["changes"][0]["token"]
        self.client.force_login(self.other)
        self.assertEqual(self.post("calendar_change", token=token).status_code, 404)
        self.client.force_login(self.doruk)
        self.assertEqual(self.post("calendar_change", token=token + "x").status_code, 400)
        self.assertEqual(self.post("calendar_change", token=token).status_code, 200)
        self.homework.refresh_from_db()
        self.assertEqual(self.homework.date, date(2026, 12, 29))

    def test_other_peoples_days_are_not_offered(self):
        other = self.software.plan.first()
        wishes = ({"do": "remove", "id": str(other.pk)}, {"do": "add", "course": "CSE311", "kind": "exam", "title": "x", "date": "2027-01-04"},
                  {"do": "open", "page": "report", "course": "CSE311"}, {"do": "open", "page": "student", "id": "STUDENT_9999"})
        for one in wishes:
            with self.subTest(wish=one):
                self.assertEqual(self.talk(wish("No.", one))[0]["changes"], [])
        self.client.force_login(self.esin)
        self.assertEqual(self.talk(wish("No.", {"do": "remove", "id": str(self.homework.pk)}))[0]["changes"], [])

    def test_a_taken_course_loses_its_button(self):
        token = signing.dumps({"user": self.doruk.pk, "do": "remove", "id": self.homework.pk}, salt=agent.SALT)
        self.eda.instructors.remove(self.doruk)
        self.assertEqual(self.post("calendar_change", token=token).status_code, 404)

    def test_no_names_or_numbers_go_out(self):
        found, sent = self.talk(wish("STUDENT_1 is first."), "How is Esin doing?")
        self.assertIn("Esin", found["text"])
        self.assertIn("STUDENT_1", sent)
        for private in ("Esin", "Doruk", "fake_student", "Demo", "@"):
            self.assertNotIn(private, sent.replace("Demo,", ""))

        _found, sent = self.talk(wish("Fine."), "Is fake_student_0007 all right?")
        self.assertNotIn("fake_student", sent)

    def test_it_knows_whom_it_talks_to_without_sending_the_name(self):
        found, sent = self.talk(wish("Your name is PERSON."), "Is my name Doruk?")
        self.assertEqual(found["text"], "Your name is Doruk.")
        self.assertIn("Is my name PERSON?", sent)
        self.assertNotIn("Doruk", sent)
        self.assertEqual((board(self.doruk, MONDAY)["name"], board(self.doruk, MONDAY)["about"]), ("Doruk", "Esin"))

    def test_student_gets_no_classmates(self):
        self.client.force_login(self.esin)
        _found, sent = self.talk(wish("Good."), "How am I doing?")
        self.assertNotIn("STUDENT_1\\\":", sent)

    def test_the_sheet_keeps_names_as_text(self):
        seat = self.eda.enrollments.exclude(student=self.esin).first()
        seat.student.first_name = '=HYPERLINK("http://x")'
        seat.student.save()
        cells = [c for sheet in load_workbook(BytesIO(workbook(self.eda))) for row in sheet for c in row if isinstance(c.value, str) and "HYPERLINK" in c.value]
        self.assertTrue(cells)
        self.assertTrue(all(c.data_type == "s" for c in cells))

    def test_the_sheet_has_every_mark(self):
        response = self.client.get(reverse("gradebook", args=[self.eda.pk]))
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.content)).worksheets[0]
        numbers = [c.value for row in sheet.iter_rows(min_row=5) for c in row[2:] if isinstance(c.value, (int, float))]
        self.assertGreaterEqual(len(numbers), Grade.objects.filter(enrollment__offering=self.eda).count())
