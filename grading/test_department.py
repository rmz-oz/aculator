"""The head's PO overview on the start page and the planned action per weak PO."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from .access import HEAD, INSTRUCTOR, STUDENT
from .accreditation import evidence
from .department import overview, term_matrix
from .late_marks import late_marks
from .materialized_views import refresh_materialized_views
from .models import (
    Assessment,
    AssessmentLOWeight,
    Course,
    CourseOffering,
    DepartmentTarget,
    Enrollment,
    Grade,
    HeadRequest,
    LearningOutcome,
    LOPOWeight,
    MarkReminder,
    POAction,
    POComponent,
    ProgramOutcome,
    Term,
)
from .target import po_target


class DepartmentOverviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        groups = {name: Group.objects.get_or_create(name=name)[0] for name in (STUDENT, INSTRUCTOR, HEAD)}
        cls.head = users.create_user("head")
        cls.head.groups.add(groups[HEAD])
        cls.teacher = users.create_user("teacher")
        cls.teacher.groups.add(groups[INSTRUCTOR])
        term = Term.objects.create(year=2026, season=Term.Season.FALL)
        cls.weak = ProgramOutcome.objects.create(code="PO1", description="Solve problems")
        strong = ProgramOutcome.objects.create(code="PO2", description="Communicate")
        components = [POComponent.objects.create(program_outcome=po, code="a") for po in (cls.weak, strong)]
        # Two courses, six students each: PO1 lands below 70 in WEAK, PO2 above it.
        for code, score in (("WEAK", 50), ("OKAY", 90)):
            course = Course.objects.create(code=code, name=code, ects=5)
            offering = CourseOffering.objects.create(course=course, term=term)
            offering.instructors.add(cls.teacher)
            component = components[0] if code == "WEAK" else components[1]
            lo = LearningOutcome.objects.create(offering=offering, code="LO1")
            LOPOWeight.objects.create(learning_outcome=lo, component=component, weight=1)
            final = Assessment.objects.create(offering=offering, name="Final", max_score=Decimal(100))
            AssessmentLOWeight.objects.create(assessment=final, learning_outcome=lo, weight=Decimal(1))
            for i in range(6):
                student = users.create_user(f"{code.lower()}{i}")
                student.groups.add(groups[STUDENT])
                enrollment = Enrollment.objects.create(offering=offering, student=student)
                Grade.objects.create(enrollment=enrollment, assessment=final, score=Decimal(score + i))
        cls.weak_offering = CourseOffering.objects.get(course__code="WEAK")
        refresh_materialized_views()

    def test_head_sees_weak_po_and_its_course(self):
        self.client.force_login(self.head)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "1 PO below 70")
        self.assertContains(response, 'id="action-PO1"')
        self.assertNotContains(response, 'id="action-PO2"')
        self.assertContains(response, reverse("course_report", args=[self.weak_offering.pk]))
        self.assertContains(response, "52.5")

    def test_instructor_gets_no_overview(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "po-overview-title")

    def test_head_writes_and_clears_an_action(self):
        self.client.force_login(self.head)
        response = self.client.post(reverse("po_action"), {"program_outcome": self.weak.pk, "text": "Extra lab"})
        self.assertRedirects(response, f"{reverse('home')}?view=skills&saved=PO1#action-PO1")
        action = POAction.objects.get(program_outcome=self.weak)
        self.assertEqual((action.text, action.updated_by, action.score_then), ("Extra lab", self.head, Decimal("52.5")))
        page = self.client.get(response["Location"])
        self.assertContains(page, "Extra lab")
        self.assertContains(page, "Change the action")
        self.client.post(reverse("po_action"), {"program_outcome": self.weak.pk, "text": "  "})
        self.assertFalse(POAction.objects.exists())

    def test_the_accreditation_file_has_every_outcome_and_no_student(self):
        POAction.objects.create(program_outcome=self.weak, text="Extra lab & a <new> project", score_then=Decimal("52.5"), updated_by=self.head)
        self.client.force_login(self.head)
        sent = self.client.get(reverse("accreditation"))
        self.assertEqual((sent.status_code, sent["Content-Type"], sent.content[:5]), (200, "application/pdf", b"%PDF-"))
        term = Term.objects.get()
        found = evidence(term)[self.weak.pk]
        self.assertEqual((found[0]["course"], found[0]["mean"], found[0]["outcomes"][0][3]), ("WEAK", Decimal("52.5"), ["Final"]))
        self.assertNotIn("weak0", str(evidence(term)))
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse("accreditation")).status_code, 404)

    def test_late_marks_and_the_reminder(self):
        quiz = Assessment.objects.create(offering=self.weak_offering, name="Quiz", max_score=Decimal(100), held_on=date(2026, 12, 1))
        Assessment.objects.create(offering=self.weak_offering, name="Later", max_score=Decimal(100), held_on=date(2027, 12, 1))
        day = date(2026, 12, 28)
        self.assertEqual([(r["work"], r["days"], r["others"], r["own"]) for r in late_marks(self.head, day)], [(quiz, 27, ["teacher"], False)])
        self.client.force_login(self.head)
        with patch("grading.late_marks.timezone.localdate", return_value=day):
            self.assertContains(self.client.get(reverse("home") + "?view=skills"), "Remind teacher")
        self.client.post(reverse("mark_remind", args=[quiz.pk]))
        self.assertEqual(MarkReminder.objects.get().sent_by, self.head)
        student = Enrollment.objects.filter(offering=self.weak_offering).first()
        Grade.objects.create(enrollment=student, assessment=quiz, score=Decimal(50))
        self.assertEqual(late_marks(self.head, day), [])

    def test_the_head_changes_the_target(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.post(reverse("target_save"), {"value": "50"}).status_code, 404)
        self.client.force_login(self.head)
        for wrong in ("", "0", "101", "abc", "-5", "²"):
            self.client.post(reverse("target_save"), {"value": wrong})
        self.assertFalse(DepartmentTarget.objects.exists())
        self.assertEqual(overview()["below_count"], 1)
        sent = self.client.post(reverse("target_save"), {"value": "50", "reason": "CC is 60, DD is 50"})
        self.assertEqual((po_target(), overview()["below_count"]), ("50", 0))
        page = self.client.get(sent["Location"])
        self.assertContains(page, "from 70 to 50")
        self.assertContains(page, "CC is 60, DD is 50")
        self.assertNotContains(page, 'id="action-PO1"')
        self.client.post(reverse("target_save"), {"value": "50"})  # the same number is no change
        self.assertEqual(DepartmentTarget.objects.count(), 1)

    def test_a_course_without_an_instructor_gets_one(self):
        self.weak_offering.instructors.clear()
        url = reverse("instructor_add", args=[self.weak_offering.pk])
        student = Enrollment.objects.filter(offering=self.weak_offering).first().student
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.post(url, {"teacher": self.teacher.pk}).status_code, 404)
        self.client.force_login(self.head)
        self.assertContains(self.client.get(reverse("home")), "Who teaches WEAK?")
        for wrong in (student.pk, "", "x"):
            self.assertEqual(self.client.post(url, {"teacher": wrong}).status_code, 400)
        self.client.post(url, {"teacher": self.teacher.pk})
        self.assertEqual(list(self.weak_offering.instructors.all()), [self.teacher])
        self.assertEqual(self.client.post(url, {"teacher": self.head.pk}).status_code, 400)  # somebody teaches it now

    def test_the_head_asks_for_a_syllabus_and_keeps_an_open_message(self):
        rows = [{"offering": self.weak_offering, "known": False}]
        HeadRequest.objects.create(to=self.teacher, sent_by=self.head, text="Please add the quiz", sent_at=timezone.now())
        with patch("grading.department_page.department_syllabuses", return_value=rows):
            self.client.force_login(self.head)
            page = self.client.get(reverse("home"))
            self.assertContains(page, "Ask teacher")
            text = page.context["missing"][0]["text"]
            self.assertTrue(text.startswith("Please add the quiz\n") and "WEAK" in text)
            sent = self.client.post(reverse("requests_send"), {"to": self.teacher.pk, "offering": self.weak_offering.pk, "text": text})
            self.assertTrue(sent["Location"].endswith(f"?view=skills#syllabus-{self.weak_offering.pk}"))
            self.assertContains(self.client.get(reverse("home")), "asked on")
        self.assertEqual(HeadRequest.objects.get().text, text)

    def test_only_the_head_writes_actions(self):
        self.client.force_login(self.teacher)
        response = self.client.post(reverse("po_action"), {"program_outcome": self.weak.pk, "text": "Mine"})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(POAction.objects.exists())
        self.client.logout()
        self.assertEqual(self.client.post(reverse("po_action")).status_code, 302)
        self.assertEqual(self.client.get(reverse("po_action")).status_code, 302)

    def test_a_bad_po_id_is_not_found(self):
        self.client.force_login(self.head)
        self.assertEqual(self.client.post(reverse("po_action"), {"program_outcome": "abc", "text": "x"}).status_code, 404)

    def test_a_recovered_po_keeps_its_note(self):
        strong = ProgramOutcome.objects.get(code="PO2")
        POAction.objects.create(program_outcome=strong, text="Kept going", score_then=None, updated_by=None)
        self.client.force_login(self.head)
        page = self.client.get(reverse("home"))
        self.assertContains(page, 'id="action-PO2"')
        self.assertContains(page, "Kept going")
        self.assertContains(page, "1 PO below 70")
        self.assertNotContains(page, "None")

    def test_term_cell_counts_each_course_once(self):
        # A third course on PO1 with one big class: its mean must not outweigh WEAK's.
        users = get_user_model().objects
        term = Term.objects.get()
        component = POComponent.objects.get(program_outcome=self.weak)
        course = Course.objects.create(code="BIG", name="Big", ects=5)
        offering = CourseOffering.objects.create(course=course, term=term)
        lo = LearningOutcome.objects.create(offering=offering, code="LO1")
        LOPOWeight.objects.create(learning_outcome=lo, component=component, weight=1)
        final = Assessment.objects.create(offering=offering, name="Final", max_score=Decimal(100))
        AssessmentLOWeight.objects.create(assessment=final, learning_outcome=lo, weight=Decimal(1))
        for i in range(30):
            enrollment = Enrollment.objects.create(offering=offering, student=users.create_user(f"big{i}"))
            Grade.objects.create(enrollment=enrollment, assessment=final, score=Decimal(90))
        refresh_materialized_views()
        row = next(row for row in overview()["rows"] if row["po"].code == "PO1")
        self.assertEqual(row["cells"][0]["value"], Decimal("71.3"))  # (52.5 + 90) / 2, not weighted by students


class DepartmentExportTests(TestCase):
    """One term as PDF and Excel (#36)."""

    @classmethod
    def setUpTestData(cls):
        DepartmentOverviewTests.setUpTestData.__func__(cls)
        cls.term = Term.objects.get()

    def workbook(self):
        self.client.force_login(self.head)
        response = self.client.get(reverse("department_export", args=[self.term.pk, "xlsx"]))
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="po-2026-fall.xlsx"')
        return load_workbook(BytesIO(response.content))

    def test_excel_holds_numbers_the_overview_shows(self):
        sheet = self.workbook()["Scores"]
        rows = [[cell.value for cell in row] for row in sheet.iter_rows(min_row=4)]
        self.assertEqual(rows[0], ["Course", "PO1", "PO2"])
        self.assertEqual(rows[1:], [["OKAY", None, 92.5], ["WEAK", 52.5, None], ["Department mean", 52.5, 92.5]])
        self.assertTrue(sheet["B6"].font.color.rgb.endswith("C21F32"))
        self.assertFalse(sheet["C5"].font.color.rgb.endswith("C21F32"))
        shown = [row["cells"][0]["value"] for row in overview()["rows"]]
        self.assertEqual(shown, [Decimal("52.5"), Decimal("92.5")])

    def test_under_five_students_no_number(self):
        for enrollment in self.weak_offering.enrollments.all()[:2]:
            enrollment.grades.all().delete()
        refresh_materialized_views()
        matrix = term_matrix(self.term)
        weak = next(row for row in matrix["courses"] if row["offering"] == self.weak_offering)
        self.assertEqual(weak["scores"], [None, None])
        self.assertEqual(matrix["department_means"], [None, Decimal("92.5")])

    def test_action_text_is_never_a_formula(self):
        POAction.objects.create(program_outcome=self.weak, text="=1+1", score_then=None, updated_by=self.head)
        cell = self.workbook()["Planned actions"]["C2"]
        self.assertEqual((cell.value, cell.data_type), ("=1+1", "s"))

    def test_turkish_pdf_opens_with_markup_in_the_text(self):
        POAction.objects.create(program_outcome=self.weak, text="Proje <b & ölçüt", score_then=None, updated_by=self.head)
        self.client.force_login(self.head)
        self.client.post(reverse("set_language"), {"language": "tr", "next": "/"})
        response = self.client.get(reverse("department_export", args=[self.term.pk, "pdf"]))
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertIn(b"SchibstedGrotesk", response.content)
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="po-2026-fall.pdf"')

    def test_a_term_without_grades_and_an_unknown_format(self):
        empty = Term.objects.create(year=2030, season=Term.Season.SPRING)
        self.client.force_login(self.head)
        for fmt, status in (("pdf", 200), ("xlsx", 200), ("csv", 404)):
            self.assertEqual(self.client.get(reverse("department_export", args=[empty.pk, fmt])).status_code, status)


class CourseThresholdTests(TestCase):
    """The class average and the share at or above the course's threshold (#20)."""

    @classmethod
    def setUpTestData(cls):
        DepartmentOverviewTests.setUpTestData.__func__(cls)
        # A score shows from two assessments on.
        quiz = Assessment.objects.create(offering=cls.weak_offering, name="Quiz", max_score=Decimal(100))
        lo = cls.weak_offering.learning_outcomes.get()
        AssessmentLOWeight.objects.create(assessment=quiz, learning_outcome=lo, weight=Decimal(1))
        for i, enrollment in enumerate(cls.weak_offering.enrollments.order_by("student__username")):
            Grade.objects.create(enrollment=enrollment, assessment=quiz, score=Decimal(50 + i))
        refresh_materialized_views()

    def report(self, threshold):
        Course.objects.filter(code="WEAK").update(threshold=threshold)
        self.client.force_login(self.teacher)
        return self.client.get(reverse("course_report", args=[self.weak_offering.pk]))

    def test_share_follows_the_course_threshold(self):
        # Scores 50 to 55: none reach 70, three reach 53, all reach 0.
        for threshold, target, share in ((None, 70, 0), (53, 53, 50), (0, 0, 100)):
            page = self.report(threshold)
            self.assertContains(page, f"At or above {target}, %")
            self.assertEqual(page.context["lo_class_share"], [Decimal(share)])
            self.assertEqual(page.context["po_class_share"], [Decimal(share)])
            self.assertEqual(page.context["lo_class_avg"], [Decimal("52.5")])


class TrendTests(TestCase):
    def test_line_needs_two_terms_and_keeps_the_target_in_view(self):
        from .department import _trend

        terms = ["2025 Fall", "2026 Spring", "2026 Fall"]
        cells = [{"value": Decimal("80.0")}, {"value": None}, {"value": Decimal("60.0")}]
        trend = _trend(terms, cells, Decimal(70))
        self.assertEqual([m["below"] for m in trend["marks"]], [False, True])
        self.assertEqual(trend["marks"][1]["x"], 114.0)  # the gap keeps its place on the time axis
        ys = [m["y"] for m in trend["marks"]]
        self.assertTrue(min(ys) < trend["target_y"] < max(ys))
        self.assertIsNone(_trend(terms, [{"value": Decimal(80)}, {"value": None}, {"value": None}], Decimal(70)))


class ReportDataTests(TestCase):
    setUpTestData = classmethod(DepartmentOverviewTests.setUpTestData.__func__)

    def test_report_data_writes_the_overview(self):
        import io
        import json
        import tempfile

        from django.core.management import call_command

        POAction.objects.create(program_outcome=self.weak, text="Extra lab", score_then=Decimal("52.5"), updated_by=self.head)
        with tempfile.TemporaryDirectory() as folder:
            call_command("report_data", output=folder, stdout=io.StringIO())
            with open(f"{folder}/po_overview.json") as file:
                data = json.load(file)
        self.assertEqual(data["target"], 70.0)
        weak = next(o for o in data["outcomes"] if o["code"] == "PO1")
        self.assertEqual((weak["mean"], weak["action"]["text"], weak["action"]["mean_then"]), (52.5, "Extra lab", 52.5))
        self.assertEqual(weak["weakest"][0]["course"], "WEAK")
