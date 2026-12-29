"""The syllabus pages, recognising a dropped file, a new course from its syllabus, and class lists."""

import json
import zipfile
from datetime import date
from io import BytesIO, StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from openpyxl import Workbook

from . import class_list, course_setup, faculty
from .access import INSTRUCTOR
from .bologna import CatalogueError, parse_course_details
from .demo import DEMO_HEAD, DEMO_INSTRUCTOR, DEMO_STUDENT, ensure_demo_plans
from .models import Course, CourseFile, CourseOffering, CourseSyllabus, Enrollment

MONDAY = date(2026, 12, 28)
PDF = b"%PDF-1.4 a syllabus"
NEW = {
    "code": "CSE 455", "title": "Deep Learning", "ects": 7, "year": 2026, "season": "fall", "outcomes": ["Train a network", "Explain a network"],
    "grading": [{"name": "Midterm", "percent": 40, "date": "2026-11-10"}, {"name": "Final", "percent": 60, "date": ""}],
    "days": [{"kind": "lecture", "week": 1, "date": "2026-10-06", "given": "", "title": "Neurons", "title_tr": "Nöronlar"},
             {"kind": "exam", "week": 0, "date": "2026-11-10", "given": "", "title": "Midterm", "title_tr": "Ara sınav"}],
}


def says(**answer):
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(answer))])


def sheet(*rows):
    book, out = Workbook(), BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(out)
    return out.getvalue()


@override_settings(CLAUDE_API_KEY="test", DEMO=False)
class CourseSetupTests(TestCase):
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
        cls.esin, cls.doruk, cls.other, cls.ahmet = (
            get_user_model().objects.get(username=n) for n in (DEMO_STUDENT, DEMO_INSTRUCTOR, "other", DEMO_HEAD))
        cls.eda, cls.ml, cls.software = (CourseOffering.objects.get(course__code=c, term__year=2026, term__season="fall") for c in ("CSE331", "CSE433", "CSE311"))

    def setUp(self):
        cache.clear()
        english = translation.override("en")
        english.__enter__()
        self.addCleanup(english.__exit__, None, None, None)
        self.client.force_login(self.doruk)
        for target, options in (("django.utils.timezone.localdate", {"return_value": MONDAY}), ("grading.bologna.fetch_details", {"side_effect": CatalogueError("no")})):
            fake = patch(target, **options)
            fake.start()
            self.addCleanup(fake.stop)

    def send(self, name, file, *args, **values):
        return self.client.post(reverse(name, args=args), {"file": SimpleUploadedFile(*file), **values})

    # The syllabus page

    def test_students_instructors_and_the_head_read_the_syllabus(self):
        url = reverse("course_syllabus", args=[self.eda.pk])
        for user, status in ((self.esin, 200), (self.doruk, 200), (self.ahmet, 200), (self.other, 404)):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, status, user.username)
        self.client.force_login(self.esin)
        self.assertContains(self.client.get(url), "Causality and Experiments")
        self.assertContains(self.client.get(url), "updated on")
        self.assertContains(self.client.get("/"), url)

    def test_the_head_sees_the_syllabuses_of_the_department(self):
        self.client.force_login(self.ahmet)
        for page in ("/", "/?view=skills"):
            self.assertContains(self.client.get(page), f'href="{reverse("course_syllabus", args=[self.ml.pk])}"')
        self.client.force_login(self.doruk)
        self.assertNotContains(self.client.get("/"), 'id="syllabuses"')

    def test_the_plan_of_the_course_comes_before_the_catalogue(self):
        page = self.client
        page.force_login(self.ahmet)
        self.assertContains(page.get(reverse("course_syllabus", args=[self.software.pk])), "come first")
        CourseSyllabus.objects.all().delete()
        self.eda.plan.all().delete()
        self.assertEqual(page.get(reverse("course_syllabus", args=[self.eda.pk])).status_code, 200)

    def test_reading_a_catalogue_page(self):
        table = "<table id='{}'>{}</table>".format
        html = (
            table("grdDers", "<tr><th>Semester</th><th>Course Unit Code</th><th>Course Unit Title</th><th>ECTS</th><th>Last</th></tr><tr><td>3</td><td>CSE 433</td><td>Learning</td><td>7</td><td>11.06.2025</td></tr>")
            + "<b>Objectives of the Course</b><p>An aim &amp;amp; more</p><b>Course Content</b><b>Course Methods and Techniques</b><b>Course Coordinator</b><i>Somebody Private</i>"
            "<b>Recommended or Required Reading</b><b>Course Notes</b><p>A book</p><b>Course Category</b><i>Midterm</i><i>2</i><i>%</i><i>40</i><i>Total</i><i>2</i><i>%</i><i>100</i>"
            + table("grdOgrenmeCiktilari", "<tr><th>No</th><th>LO</th></tr><tr><td>1</td><td>Learn</td></tr>")
            + table("grdDersKonu", "<tr><th>Week</th><th>Topics</th><th>Materials</th></tr><tr><td>1</td><td>Giriş</td><td>Introduction</td></tr><tr><td>2</td><td>Lineer</td><td>Linear</td></tr><tr><td>3</td><td>Çok</td><td>Many</td></tr>")
        )
        found = parse_course_details(html, "en")
        self.assertEqual((found["objective"], found["reading"], found["updated"]), ("An aim & more", ["A book"], "11.06.2025"))
        self.assertEqual(found["grading"], [{"name": "Midterm", "count": 2, "percent": 40}])
        self.assertEqual([w["topic"] for w in found["weeks"]], ["Introduction", "Linear", "Many"])
        self.assertNotIn("Private", json.dumps(found))

    # What a file is

    def test_a_telling_name_needs_no_outside_service(self):
        with patch("anthropic.Anthropic") as service:
            found = self.send("file_recognise", ("CSE331_Syllabus_2026.pdf", PDF)).json()
            self.assertEqual((found["kind"], found["course"], found["code"]), ("syllabus", self.eda.pk, "CSE 331"))
            self.assertEqual(self.send("file_recognise", ("CSE 331 - Ödev 4.pdf", PDF)).json()["kind"], "homework")
            taken = self.send("file_recognise", ("CSE321_Syllabus.pdf", PDF)).json()
            self.assertIn("Other", taken["taken"])
            new = self.send("file_recognise", ("CSE455 izlence.pdf", PDF)).json()
            self.assertEqual((new["course"], new["taken"], new["code"]), (0, "", "CSE 455"))
        service.assert_not_called()

    def test_another_file_is_looked_at(self):
        with patch("anthropic.Anthropic") as service:
            service.return_value.beta.messages.create.return_value = says(kind="homework", code="CSE 433", title="")
            self.assertEqual(self.send("file_recognise", ("scan.pdf", PDF)).json()["course"], self.ml.pk)
            service.return_value.beta.messages.create.return_value = says(kind="other", code="", title="")
            self.assertEqual(self.send("file_recognise", ("scan.pdf", PDF)).json()["kind"], "")

    def test_students_cannot_use_any_of_it(self):
        self.client.force_login(self.esin)
        for name in ("file_recognise", "course_read", "course_new"):
            self.assertEqual(self.send(name, ("a.pdf", PDF)).status_code, 404, name)

    # A new course

    def read(self, **changes):
        with patch("anthropic.Anthropic") as service:
            service.return_value.beta.messages.create.return_value = says(**{**NEW, **changes})
            return self.send("course_read", ("s.pdf", PDF))

    def test_a_course_from_its_syllabus(self):
        found = self.read().json()
        self.assertEqual((found["code"], found["weeks"], found["days"], len(found["outcomes"])), ("CSE 455", 1, 1, 2))
        self.assertFalse(Course.objects.filter(code="CSE455").exists())  # only looked at so far
        answer = self.send("course_new", ("s.pdf", PDF), token=found["token"]).json()
        offering = CourseOffering.objects.get(course__code="CSE455")
        self.assertEqual((answer["course"], answer["now"], list(offering.instructors.all()), offering.ects), (offering.pk, True, [self.doruk], 7))
        self.assertEqual((offering.assessments.count(), offering.learning_outcomes.count(), offering.plan.count(), offering.enrollments.count()), (2, 2, 2, 0))
        self.assertEqual(offering.files.get().kind, CourseFile.Kind.SYLLABUS)
        self.assertEqual(self.send("course_new", ("s.pdf", PDF), token=found["token"]).status_code, 409)
        ensure_demo_plans()  # a restart keeps the course with its instructor
        self.assertTrue(offering.instructors.filter(pk=self.doruk.pk).exists())

    def test_nobody_gets_into_a_running_course(self):
        response = self.read(code="CSE311")
        self.assertEqual(response.status_code, 409)
        self.assertIn("head of department", response.json()["problem"])
        token = course_setup.sign(self.doruk, {"code": "CSE311", "year": 2026, "season": "fall", "title": "x", "ects": 6})
        self.assertEqual(self.send("course_new", ("s.pdf", PDF), token=token).status_code, 409)
        self.assertFalse(self.software.instructors.filter(pk=self.doruk.pk).exists())

    def test_the_proposal_is_signed_for_one_person(self):
        token = self.read().json()["token"]
        self.client.force_login(self.other)
        for sent in (token, token[:-3] + "abc", ""):
            self.assertEqual(self.send("course_new", ("s.pdf", PDF), token=sent).status_code, 409)
        self.assertFalse(Course.objects.filter(code="CSE455").exists())

    def test_an_old_syllabus_comes_without_its_days(self):
        found = self.read(year=2024).json()
        self.assertEqual((found["old"], found["weeks"], found["days"], found["term"]), (True, 0, 0, "2026 Fall"))
        self.assertEqual(self.read(code="").status_code, 422)

    # A class list

    LIST = (["CSE 433 class"], ["No", "Student number", "Name", "Surname", "E-mail"], [1, 210400001, "Ada", "Kaya", "a@example.com"], [2, "210400002", "Can", "Öz", ""])

    def test_a_class_list_is_read_here(self):
        for data, ending in ((sheet(*self.LIST), ".xlsx"), ("Öğrenci No;Ad Soyad\n210400001;Ada Kaya\n210400002;Can Öz\n".encode("cp1254"), ".csv")):
            self.assertEqual(class_list.read(data, ending), [{"number": "210400001", "first": "Ada", "last": "Kaya"}, {"number": "210400002", "first": "Can", "last": "Öz"}])
        self.assertEqual((class_list.read(b"broken", ".xlsx"), class_list.read(b"a,b\n1,2\n", ".csv"), class_list.read(b"", ".csv")), ([], [], []))

    def test_students_join_the_class(self):
        with patch("anthropic.Anthropic") as service:
            found = self.send("file_recognise", ("list.xlsx", sheet(*self.LIST))).json()
        service.assert_not_called()
        self.assertEqual((found["kind"], found["course"], found["students"], found["refused"]), ("class_list", self.ml.pk, 2, False))
        self.assertEqual(self.send("class_add", ("list.xlsx", sheet(*self.LIST)), self.ml.pk).json()["added"], 2)
        ada = get_user_model().objects.get(username="210400001")
        self.assertEqual((ada.get_full_name(), ada.email, ada.has_usable_password()), ("Ada Kaya", "", False))
        self.assertEqual(self.send("class_add", ("list.xlsx", sheet(*self.LIST)), self.ml.pk).json()["added"], 0)
        self.assertEqual(self.send("class_add", ("list.xlsx", sheet(*self.LIST)), self.software.pk).status_code, 404)

    @override_settings(DEMO=True)
    def test_the_open_demonstration_takes_only_made_up_students(self):
        before = Enrollment.objects.count()
        self.assertTrue(self.send("file_recognise", ("list.xlsx", sheet(*self.LIST))).json()["refused"])
        self.assertEqual(self.send("class_add", ("list.xlsx", sheet(*self.LIST)), self.ml.pk).status_code, 403)
        self.assertEqual(Enrollment.objects.count(), before)
        made_up = sheet(["Student number", "Name"], ["fake_student_0007", "Student7"], ["fake_student_0008", "Student8"])
        self.assertEqual(self.send("class_add", ("list.xlsx", made_up), self.ml.pk).json()["added"], 2)


class UploadLimitTests(TestCase):
    """The open demonstration: what a stranger uploads must not take the server or the database down."""

    def test_a_workbook_that_opens_into_too_much_is_not_read(self):
        out = BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as box:
            box.writestr("xl/workbook.xml", b"0" * (class_list.UNPACKED + 1))
        self.assertLess(len(out.getvalue()), 1024 * 1024)
        with patch("grading.class_list.load_workbook") as opened:
            self.assertEqual(faculty._tabs(out.getvalue()), [])
            self.assertEqual(class_list.read(out.getvalue(), ".xlsx"), [])
        opened.assert_not_called()

    def test_the_demonstration_has_room_for_so_many_files(self):
        with patch("grading.course_setup.DEMO_ROOM", 10):
            with override_settings(DEMO=True):
                self.assertTrue(course_setup.no_room(11))
                self.assertFalse(course_setup.no_room(10))
            with override_settings(DEMO=False):
                self.assertFalse(course_setup.no_room(11))
