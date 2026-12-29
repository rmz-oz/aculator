"""The mark sheet on the page, the faculty's form in and out, and editing a syllabus and a file."""

import json
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache, caches
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from openpyxl import Workbook, load_workbook

from . import faculty, marksheet, workbook
from .access import INSTRUCTOR
from .explain import explain_all
from .materialized_views import refresh_scores
from .models import (
    Assessment,
    AssessmentLOWeight,
    Course,
    CourseFile,
    CourseOffering,
    Enrollment,
    Grade,
    LearningOutcome,
    LOPOWeight,
    PlanItem,
    POComponent,
    ProgramOutcome,
    ScanSession,
    ScanSheet,
    Term,
)
from .services import lo_scores, report_scores_from_views, student_po_scores

QUESTIONS = [{"name": "Q1", "topic": "Trees", "max": 40, "los": {"LO1": 4}}, {"name": "Q2", "topic": "", "max": 60, "los": {"LO1": 1, "LO2": 5}}]


@override_settings(DEMO=False)
class MarkSheetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.teacher = users.create_user("teacher")
        cls.teacher.groups.add(Group.objects.get_or_create(name=INSTRUCTOR)[0])
        cls.course = Course.objects.create(code="CSE900", name="Trees", ects=5)
        cls.offering = CourseOffering.objects.create(course=cls.course, term=Term.objects.create(year=2026, season=Term.Season.FALL))
        cls.offering.instructors.add(cls.teacher)
        cls.los = [LearningOutcome.objects.create(offering=cls.offering, code=f"LO{n}", description=f"Outcome {n}") for n in (1, 2)]
        cls.parts = [POComponent.objects.create(program_outcome=ProgramOutcome.objects.create(code=code), code="a") for code in ("PO1", "PO2")]
        LOPOWeight.objects.create(learning_outcome=cls.los[0], component=cls.parts[0], weight=4)
        cls.exam = Assessment.objects.create(offering=cls.offering, name="Midterm", max_score=100, percent=40, questions=QUESTIONS, held_on=date(2026, 12, 14))
        cls.seat = Enrollment.objects.create(offering=cls.offering, student=users.create_user("20260001", first_name="Student", last_name="One"))

    def setUp(self):
        cache.clear()
        caches["undo"].clear()
        self.client.force_login(self.teacher)

    def save(self, code=200, **data):
        answer = self.client.post(reverse("mark_sheet_save", args=[self.offering.pk]), json.dumps(data), content_type="application/json")
        self.assertEqual(answer.status_code, code, answer.content[:300])
        return answer.json()

    def change(self, code=200, **data):
        exam = next(e for e in marksheet.state(self.offering)["exams"] if e["id"] == self.exam.pk)
        return self.save(code, do="exam", exam=self.exam.pk, base=exam["base"], **data)

    def row(self, key):
        return next((r for e in marksheet.state(self.offering)["exams"] if e["id"] == self.exam.pk for r in e["rows"] if r["key"] == key), None)

    def upload(self, data, sure=False, name="form.xlsx"):
        return self.client.post(reverse("mark_sheet_upload", args=[self.offering.pk]), {"file": SimpleUploadedFile(name, data), **({"sure": "1"} if sure else {})})

    def test_typed_marks_are_kept_and_checked(self):
        self.change(rows=[{"key": "", "number": "7", "name": "Student 7", "scores": [30, None]}, {"key": "20260001", "number": "20260001", "name": "Student One", "scores": [0, 12.5]}])
        self.assertEqual(self.row("7")["scores"], [30, None])
        self.assertEqual(self.row("20260001")["scores"], [0, 12.5])
        self.assertEqual(ScanSession.objects.count(), 1)
        self.change(422, rows=[{"key": "7", "number": "7", "name": "", "scores": [41, 1]}])
        self.change(422, rows=[{"key": "", "number": "7", "name": "Another", "scores": [1, 1]}])
        self.assertEqual(self.row("7")["scores"], [30, None])
        self.change(rows=[{"key": "7", "number": "8", "name": "Student 8", "scores": [30, 60], "absent": True}])
        self.assertIsNone(self.row("7"))
        self.assertEqual((self.row("8")["scores"], self.row("8")["absent"]), ([None, None], True))
        self.change(gone=[self.row("8")["id"]])
        self.assertIsNone(self.row("8"))

    def test_a_mark_changed_elsewhere_is_not_written_over(self):
        """Two pages open on one student: the second save is told, and nothing is lost."""
        self.change(rows=[{"key": "", "number": "7", "name": "Seven", "scores": [30, None], "seen": None}])
        self.change(rows=[{"key": "7", "number": "7", "name": "Seven", "scores": [30, 50], "seen": [30, None]}])
        told = self.change(422, rows=[{"key": "7", "number": "7", "name": "Seven", "scores": [12, None], "seen": [30, None]}])
        self.assertIn("Seven", told["problem"])
        self.assertEqual(self.row("7")["scores"], [30, 50])
        self.change(rows=[{"key": "7", "number": "7", "name": "Seven", "scores": [30, 50], "seen": [30, None]}])  # the same mark twice is no conflict
        self.change(rows=[{"key": "7", "number": "7", "name": "Seven", "scores": [None, None], "absent": True, "seen": [30, 50]}])
        self.change(422, rows=[{"key": "7", "number": "7", "name": "Seven", "scores": [9, None], "seen": [None, None], "was_absent": False}])
        self.assertTrue(self.row("7")["absent"])

    def test_absent_can_be_taken_back(self):
        Grade.objects.create(assessment=self.exam, enrollment=self.seat, score=0, status=Grade.Status.ABSENT)
        self.assertTrue(self.row("20260001")["absent"])
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "scores": [None, None], "absent": False, "seen": [None, None], "was_absent": True}])
        self.assertFalse(self.row("20260001")["absent"])

    def test_marks_stay_with_their_question(self):
        self.change(rows=[{"key": "", "number": "7", "name": "", "scores": [30, 50]}])
        new = [{**QUESTIONS[1], "from": 1}, {"name": "Q3", "max": 5, "los": {"LO2": 9, "LO7": 3}, "from": None}, {**QUESTIONS[0], "from": 0}]
        self.change(questions=new)
        self.assertEqual(self.row("7")["scores"], [50, None, 30])
        self.exam.refresh_from_db()
        self.assertEqual(self.exam.questions[1]["los"], {"LO2": 5})
        self.assertEqual(ScanSession.objects.get().question_max, [60, 5, 40])
        self.change(422, questions=[{**new[0], "from": 0, "max": 49}, {**new[1], "from": 1}, {**new[2], "from": 2}])
        self.change(422, questions=[{**new[0], "from": 0}, {**new[1], "from": 1, "name": "q2"}])
        self.save(422, do="exam", exam=self.exam.pk, base="old", rows=[])

    def test_exams_levels_and_course_marks(self):
        quiz = self.save(do="add", name="Final")["added"]
        self.save(422, do="add", name="midterm")
        self.save(do="delete", exam=quiz)
        self.save(do="levels", levels={"PO1": {"LO1": 0}, "PO2": {"LO2": 5}, "PO9": {"LO1": 3}})
        self.assertEqual(list(LOPOWeight.objects.values_list("component__program_outcome__code", "learning_outcome__code", "weight")), [("PO2", "LO2", 5)])
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "scores": [40, 35]}, {"key": "", "number": "9", "name": "Not in class", "scores": [1, 1]}])
        self.assertFalse(Grade.objects.exists())
        self.assertEqual(self.save(do="grades", exam=self.exam.pk)["changed"], 1)
        self.assertEqual(Grade.objects.get().score, Decimal(75))
        self.assertEqual(self.save(do="grades", exam=self.exam.pk)["changed"], 0)
        self.save(422, do="delete", exam=self.exam.pk)
        self.assertEqual({w.learning_outcome.code for w in AssessmentLOWeight.objects.all()}, {"LO1", "LO2"})

    def test_blank_form_has_no_names_and_comes_back(self):
        self.change(rows=[{"key": "", "number": "7", "name": "Student 7", "scores": [30, 50]}])
        blank = b"".join(self.client.get(reverse("mark_form", args=[self.offering.pk]) + "?blank"))
        found = faculty.read(blank)
        self.assertEqual((len(found), found[0]["students"], found[0]["percent"]), (1, [], 40))
        self.assertEqual([(q["name"], q["max"], q["los"]) for q in found[0]["questions"]], [(q["name"], q["max"], q["los"]) for q in QUESTIONS])
        self.assertEqual(self.upload(blank).json()["exams"][0]["marked"], 0)
        self.upload(blank, sure=True)
        self.assertEqual(self.row("7")["scores"], [30, 50])  # a form without marks leaves the marks alone
        filled = b"".join(self.client.get(reverse("mark_form", args=[self.offering.pk])))
        self.assertEqual(faculty.read(filled)[0]["students"], [{"number": "7", "name": "Student 7", "scores": [30, 50], "absent": False}, {"number": "20260001", "name": "Student One", "scores": [None, None], "absent": False}])

    def form(self, *people, los=("LO1", "LO2")):
        return faculty.write("CSE900", "Trees", [(lo, "") for lo in los], ["PO1", "PO2"], {("PO2", "LO1"): 3}, [
            {"name": "Midterm", "percent": 40, "questions": QUESTIONS}, {"name": "Project", "percent": 60, "questions": QUESTIONS[:1]}], people)

    def test_filled_form_goes_in_and_can_be_taken_back(self):
        self.change(rows=[{"key": "", "number": "7", "name": "Student 7", "scores": [30, 50]}])
        data = self.form(("20260001", "Student One", {0: [40, 70], 1: [20]}), ("5", "Student 5", {0: "absent"}))
        seen = self.upload(data).json()["exams"]
        self.assertEqual([(e["name"], e["new"], e["marked"], e["over"], e["had"]) for e in seen], [("Midterm", False, 2, 1, 0), ("Project", True, 1, 0, 0)])
        self.assertEqual(self.row("7")["scores"], [30, 50])  # looking changes nothing
        done = self.upload(data, sure=True).json()["done"]
        self.assertEqual((done["exams"], done["students"], done["over"], done["hidden"]), (2, 2, 1, 0))
        self.assertEqual(self.row("7")["scores"], [30, 50])  # not in the file, so it stays: the file may be older than the paper
        self.assertEqual((self.row("20260001")["scores"], self.row("20260001")["unsure"]), ([40, None], [1]))
        self.assertTrue(self.row("5")["absent"])
        self.assertEqual(list(LOPOWeight.objects.values_list("component__program_outcome__code", "weight")), [("PO2", 3)])
        self.save(do="undo")
        self.assertEqual(self.row("7")["scores"], [30, 50])
        self.assertEqual(self.offering.assessments.count(), 1)
        self.assertEqual(list(LOPOWeight.objects.values_list("component__program_outcome__code", "weight")), [("PO1", 4)])

    @override_settings(DEMO=True)
    def test_open_demonstration_takes_no_real_names(self):
        done = self.upload(self.form(("20269999", "Somebody Real", {0: [1, 2], 1: [3]})), sure=True).json()["done"]
        self.assertGreater(done["hidden"], 0)
        self.assertFalse(ScanSheet.objects.filter(name__contains="Real").exists() or ScanSheet.objects.filter(student_number="20269999").exists())
        self.assertEqual(len({s.student_number for s in ScanSheet.objects.all()}), 1)  # the same person in both exams

    def scores(self):
        """{LO code: score} of the student from the service and from the score table, which must agree."""
        refresh_scores([self.offering.pk])
        service = {LearningOutcome.objects.get(pk=lo).code: float(score) for lo, score in lo_scores(self.seat).items()}
        table = {LearningOutcome.objects.get(pk=lo).code: float(score) for lo, score in report_scores_from_views([self.seat])[self.seat.pk][0].items()}
        self.assertEqual({k: round(v, 9) for k, v in service.items()}, {k: round(v, 9) for k, v in table.items()})
        return {k: round(v, 1) for k, v in service.items()}

    def test_outcomes_come_from_the_questions(self):
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "scores": [40, 30]}])
        self.assertEqual(self.scores(), {})  # nothing before the instructor writes the course mark
        self.save(do="grades", exam=self.exam.pk)
        self.assertEqual(self.scores(), {"LO1": 86.4, "LO2": 50.0})  # (4 x 40 + 30) / (4 x 40 + 60) and 30 / 60
        self.change(questions=[{**QUESTIONS[0], "from": 0, "los": {"LO1": 4, "LO2": 5}}, {**QUESTIONS[1], "from": 1}])
        self.assertEqual(self.scores(), {"LO1": 86.4, "LO2": 70.0})
        grade = Grade.objects.get()
        grade.score = 90  # a mark given elsewhere: the paper no longer says how it came about
        grade.save()
        self.assertEqual(self.scores(), {"LO1": 90.0, "LO2": 90.0})
        self.save(do="grades", exam=self.exam.pk)
        self.assertEqual(self.scores(), {"LO1": 86.4, "LO2": 70.0})
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "absent": True}])
        self.save(do="grades", exam=self.exam.pk)
        self.assertEqual(self.scores(), {"LO1": 0.0, "LO2": 0.0})

    def test_a_corrected_paper_moves_the_outcomes(self):
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "scores": [40, 30]}])
        self.save(do="grades", exam=self.exam.pk)
        refresh_scores([self.offering.pk])
        connection.run_on_commit.clear()  # the changes above, whose refresh the test's own transaction never runs
        paper = ScanSheet.objects.get()
        paper.scores = [10, 60]  # the same total from other questions
        with self.captureOnCommitCallbacks(execute=True):
            paper.save()
        found = report_scores_from_views([self.seat])[self.seat.pk][0]
        self.assertEqual(round(float(found[self.los[1].pk])), 100)

    def test_the_explanation_uses_the_questions(self):
        LOPOWeight.objects.create(learning_outcome=self.los[1], component=self.parts[0], weight=3)
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "scores": [40, 30]}])
        self.save(do="grades", exam=self.exam.pk)
        refresh_scores([self.offering.pk])
        scores = student_po_scores(self.seat.student)
        explained = explain_all(self.seat.student)
        self.assertTrue(explained)
        for code, found in explained.items():
            self.assertAlmostEqual(float(found.score), float(scores[code]), places=6)
            self.assertAlmostEqual(float(sum(part.contribution for part in found.grades)), float(found.score), places=6)
            self.assertEqual(len(found.grades), 1)
            shown = {lo.key[2]: lo.score for lo in found.los}
            for lo, score in report_scores_from_views([self.seat])[self.seat.pk][0].items():
                if lo in shown:
                    self.assertAlmostEqual(float(shown[lo]), float(score), places=6)

    def test_the_form_of_the_faculty_is_read_too(self):
        """Its students stand side by side, its labels are Turkish, and its tables may stand anywhere."""
        book = Workbook()
        sheet = book.active
        sheet.title = "Midterm"
        for at, values in {
            "B1": ["Sınavın Dersin Genel Notuna Etkı Yuzdesı", None, 40], "B4": ["PÇXÖÇ"], "D5": ["ÖÇ1", "ÖÇ2"], "C6": ["PÇ1", 2, 0], "C7": ["PÇ2", 0, 5],
            "K4": ["ÖÇXSORU"], "M5": ["A", "B"], "L6": ["ÖÇ1", 3, 0], "L7": ["ÖÇ2", 0, 4],
            "K17": ["SORUXÖğrenci"], "L18": ["Student", "Student"], "L19": ["7", "8"], "K20": ["Öğrenci No", 7, 8], "K21": ["A", 30, "sınava girmedi"], "K22": ["B", 50, None],
            "K32": ["Puan Ağırlığı(PA)"], "K33": ["A", 40], "K34": ["B", 60],
        }.items():
            for i, value in enumerate(values):
                sheet[at].offset(0, i).value = value
        out = BytesIO()
        book.save(out)
        found, = faculty.read(out.getvalue())
        self.assertEqual((found["percent"], found["matrix"]), (40, {("PO1", "LO1"): 2, ("PO1", "LO2"): 0, ("PO2", "LO1"): 0, ("PO2", "LO2"): 5}))
        self.assertEqual([(q["name"], q["max"], q["los"]) for q in found["questions"]], [("A", 40, {"LO1": 3}), ("B", 60, {"LO2": 4})])
        self.assertEqual([(s["name"], s["scores"], s["absent"]) for s in found["students"]], [("Student 7", [30, 50], False), ("Student 8", [None, None], True)])
        levels = faculty.links(out.getvalue(), "Midterm", ["A", "B"])
        self.assertEqual((levels["los"], levels["matrix"], levels["wrong"], levels["other"]), ({"a": {"LO1": 3}, "b": {"LO2": 4}}, found["matrix"], 0, []))

    def table(self, *lines):
        book = Workbook()
        for line in lines:
            book.active.append(line)
        out = BytesIO()
        book.save(out)
        return out.getvalue()

    def levels(self, data, code=200, **more):
        answer = self.client.post(reverse("exam_levels", args=[self.exam.pk]), {"file": SimpleUploadedFile("levels.xlsx", data), **more})
        self.assertEqual(answer.status_code, code, answer.content)
        return answer.json()

    def test_scores_follow_the_levels_file(self):
        first, second = (q["name"] for q in QUESTIONS)
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "scores": [40, 30]}])
        self.save(do="grades", exam=self.exam.pk)
        self.assertEqual(marksheet.level_source(Assessment.objects.get(pk=self.exam.pk)), ("typed", ""))
        data = self.table(["Question", "LO1: Explain", "LO 2", "LO7"], [first, 0, 5, 1], [second, 2, 0, 0], ["Z9", 1, 1, 1], [], ["", "PO1", "PO2"], ["LO1", 0, 4], ["LO2", 1, 0])
        seen = self.levels(data)
        self.assertEqual((seen["los"], seen["unknown"], seen["pos"]), ({first: {"LO2": 5}, second: {"LO1": 2}}, ["LO7"], ["PO1", "PO2"]))
        self.assertEqual(self.scores(), {"LO1": 86.4, "LO2": 50.0})  # looking changes nothing
        self.levels(data, sure="1")
        self.assertEqual(self.scores(), {"LO1": 50.0, "LO2": 100.0})
        self.assertEqual(marksheet.level_source(Assessment.objects.get(pk=self.exam.pk)), ("file", "levels.xlsx"))
        self.assertEqual(sorted(LOPOWeight.objects.values_list("component__program_outcome__code", "learning_outcome__code", "weight")), [("PO1", "LO2", 1), ("PO2", "LO1", 4)])
        # A new topic leaves the levels the file's; a level typed over it does not.
        now = Assessment.objects.get(pk=self.exam.pk).questions
        self.change(questions=[{**q, "topic": "Graphs", "from": i} for i, q in enumerate(now)])
        self.assertEqual(marksheet.level_source(Assessment.objects.get(pk=self.exam.pk))[0], "file")
        self.change(questions=[{**q, "los": {"LO1": 1, "LO2": 1}, "from": i} for i, q in enumerate(now)])
        self.assertEqual(marksheet.level_source(Assessment.objects.get(pk=self.exam.pk))[0], "typed")
        # An LO the file no longer measures leaves the exam.
        self.levels(self.table(["", first, second], ["LO1", 3, 3]), sure="1")
        self.assertEqual(self.scores(), {"LO1": 70.0})
        blank = self.client.get(reverse("exam_levels_form", args=[self.exam.pk])).content
        self.assertEqual(self.levels(blank)["los"], {first: {"LO1": 3}, second: {"LO1": 3}})

    def test_a_levels_file_that_cannot_be_used(self):
        first = QUESTIONS[0]["name"]
        for data, word in ((self.table(["Question", "LO1", "LO2"], [first, 7, 0.4]), "2 levels"), (self.table(["Question", "LO1", "LO2"], ["Z9", 1, 1]), "did not find"),
                           (self.table(["Question", "LO1", "LO2"], [first, 0, 0]), "is 0")):
            self.assertIn(word, self.levels(data, 422)["problem"])
        self.client.force_login(self.seat.student)
        self.assertEqual(self.client.post(reverse("exam_levels", args=[self.exam.pk])).status_code, 404)

    def test_a_sheet_name_works_in_numbers(self):
        book = Workbook()
        self.assertEqual(faculty._tab(book, "PÇ x ÖÇ"), "PC x OC")
        self.assertEqual(faculty._tab(book, "Çalışma 1"), "Calisma 1")
        self.assertEqual(faculty._tab(book, "Ödev 1"), "Ödev 1")

    def test_no_text_is_cut_in_the_workbook(self):
        """Every text fits its column and row, no cells are merged, and no sheet is without a table."""
        self.offering.learning_outcomes.filter(code="LO1").update(description="Explain and compare the ways a tree is walked, " * 5)
        people = [{"key": "", "number": f"2026{n:05}", "name": f"Abdurrahman Muhammed Emin {n} Karaosmanoglulari", "scores": [40, 30]} for n in range(60)]
        self.change(questions=[{**QUESTIONS[0], "topic": "Walking, balancing and rebuilding very large trees", "from": 0}, {**QUESTIONS[1], "from": 1}])
        self.change(rows=people)
        for language in ("en", "tr"):
            with translation.override(language):
                files = [workbook.build(self.exam), marksheet.form(self.offering), marksheet.levels_form(self.exam)]
            for data in files:
                for sheet in load_workbook(BytesIO(data)).worksheets:
                    self.assertFalse(sheet.merged_cells.ranges)
                    self.assertFalse(sheet.sheet_view.showGridLines)
                    for cell in (cell for row in sheet.iter_rows(min_row=2) for cell in row if isinstance(cell.value, str) and cell.data_type != "f"):
                        width = sheet.column_dimensions[cell.column_letter].width
                        need = faculty.lines(cell.value, width) if cell.alignment.wrap_text else 1
                        height = sheet.row_dimensions[cell.row].height or 18
                        self.assertGreaterEqual(height, need * faculty.LINE, (sheet.title, cell.coordinate, cell.value))
                        longest = cell.value.split() if cell.alignment.wrap_text else [cell.value]
                        self.assertLessEqual(max(map(len, longest)), width, (sheet.title, cell.coordinate, cell.value))

    def test_homework_has_a_tab_but_no_table_in_the_form(self):
        Assessment.objects.create(offering=self.offering, name="Homework 1", max_score=100)
        self.assertEqual(len(marksheet.state(self.offering)["exams"]), 2)
        self.assertEqual([e["name"] for e in faculty.read(marksheet.form(self.offering))], ["Midterm"])

    def test_the_workbook_goes_round_the_whole_term(self):
        self.change(rows=[{"key": "20260001", "number": "20260001", "name": "Student One", "scores": [30, 50]}, {"key": "", "number": "7", "name": "Student 7", "scores": [10, 20]}])
        old = workbook.build(self.exam)
        final = Assessment.objects.create(offering=self.offering, name="Final", max_score=100, questions=[{"name": "Q1", "topic": "", "max": 100, "los": {}}])
        Assessment.objects.create(offering=self.offering, name="Homework 1", max_score=50)
        session = ScanSession.objects.create(assessment=final, created_by=self.teacher, question_max=[100], parts=["Q1"], covers=True)
        ScanSheet.objects.create(session=session, student_number="20260001", name="Student One", scores=[80], confidence=[1, 1], crops=["picture"])
        self.assertEqual([(e["name"], [s["scores"] for s in e["students"]]) for e in faculty.read(workbook.build(final))], [("Midterm", [[10, 20], [30, 50]]), ("Final", [[None], [80]])])

        book = load_workbook(BytesIO(workbook.build(final)))
        marks = book["Marks"]
        heads = {cell.value: cell.column for cell in marks[8]}
        for head, value in (("Attendance (%)", 90), ("Letter grade", "BA"), ("Note", "came late"), ("Homework 1", 40)):
            marks.cell(10, heads[head]).value = value
        next(row for row in book["Final"].iter_rows() if row[0].value == "20260001")[3].value = 85
        changed = BytesIO()
        book.save(changed)
        seen = self.upload(changed.getvalue()).json()
        self.assertEqual(([(e["name"], e["had"]) for e in seen["exams"]], seen["beside"]), ([("Midterm", 0), ("Final", 1)], 1))
        self.upload(changed.getvalue(), sure=True)
        paper = ScanSheet.objects.get(session=session)
        self.assertEqual((paper.scores, paper.crops), ([85], ["picture"]))  # the same paper, corrected
        self.offering.refresh_from_db()
        marks = load_workbook(BytesIO(workbook.build(final)), data_only=True)["Marks"]
        self.assertEqual([marks.cell(10, heads[head]).value for head in ("Attendance (%)", "Letter grade", "Note", "Homework 1", "Final")], [90, "BA", "came late", 40, 85])

        self.upload(old, sure=True)  # a file from before the final takes nothing away
        self.assertEqual(ScanSheet.objects.get(session=session).scores, [85])
        self.offering.refresh_from_db()
        self.assertEqual(self.offering.beside["20260001"]["letter"], "BA")

    def test_questions_of_earlier_terms_can_be_copied(self):
        past = CourseOffering.objects.create(course=self.course, term=Term.objects.create(year=2025, season=Term.Season.FALL))
        Assessment.objects.create(offering=past, name="Midterm", max_score=100, questions=QUESTIONS)
        self.assertEqual(marksheet.state(self.offering, self.teacher)["earlier"], [])  # somebody else taught it
        past.instructors.add(self.teacher)
        self.assertEqual([len(e["questions"]) for e in marksheet.state(self.offering, self.teacher)["earlier"]], [2])

    def test_a_wrong_file_is_refused(self):
        self.assertEqual(self.upload(b"nothing").status_code, 400)
        self.assertEqual(self.upload(faculty.write("A", "B", [], [], {}, [])).status_code, 422)
        self.assertEqual(self.upload(b"x", name="form.numbers").status_code, 400)

    def test_page_opens(self):
        self.assertContains(self.client.get(reverse("mark_sheet", args=[self.offering.pk])), "Midterm")
        self.assertEqual(self.client.get(reverse("mark_sheet", args=[self.offering.pk]) + "?json").json()["exams"][0]["name"], "Midterm")

    def syllabus(self, code=200, **data):
        answer = self.client.post(reverse("syllabus_save", args=[self.offering.pk]), json.dumps(data), content_type="application/json")
        self.assertEqual(answer.status_code, code, answer.content)
        self.offering.refresh_from_db()
        return self.client.get(reverse("course_syllabus", args=[self.offering.pk]))

    def test_syllabus_is_edited_in_place(self):
        self.assertContains(self.syllabus(part="objective", text="All about trees"), "All about trees")
        self.assertContains(self.syllabus(part="reading", rows=[{"text": "The Tree Book"}, {"text": " "}]), "The Tree Book")
        self.assertContains(self.syllabus(part="weeks", rows=[{"id": 0, "text": "Roots", "date": ""}]), "Roots")
        self.assertFalse(self.offering.plan.exists())
        self.syllabus(part="weeks", rows=[{"id": 0, "text": "Roots", "date": "2026-10-05"}, {"id": 0, "text": "Leaves", "date": ""}])
        self.assertEqual(list(self.offering.plan.order_by("date").values_list("title", "date", "week")), [("Roots", date(2026, 10, 5), 1), ("Leaves", date(2026, 10, 12), 2)])
        first = self.offering.plan.order_by("date").first()
        self.syllabus(part="weeks", rows=[{"id": first.pk, "text": "Deep roots", "date": "2026-10-05"}])
        self.assertEqual(self.offering.plan.get().title, "Deep roots")
        self.syllabus(422, part="other")

    def test_grading_and_outcomes_keep_what_has_marks(self):
        PlanItem.objects.create(offering=self.offering, kind="exam", title="Midterm", date=date(2026, 12, 14))
        Grade.objects.create(enrollment=self.seat, assessment=self.exam, score=50)
        self.syllabus(part="grading", rows=[{"id": self.exam.pk, "name": "Midterm", "percent": "45", "date": "2026-12-15"}, {"id": 0, "name": "Final", "percent": "55", "date": ""}])
        self.assertEqual(self.offering.plan.get().date, date(2026, 12, 15))
        self.syllabus(422, part="grading", rows=[{"id": 0, "name": "Final 2", "percent": "55", "date": ""}])
        self.assertEqual(self.offering.assessments.count(), 2)
        AssessmentLOWeight.objects.create(assessment=self.exam, learning_outcome=self.los[0], weight=1)
        self.syllabus(422, part="outcomes", rows=[{"id": self.los[1].pk, "text": "Outcome 2"}])
        self.syllabus(part="outcomes", rows=[{"id": self.los[0].pk, "text": "Grow a tree"}, {"id": 0, "text": "Cut a tree"}])
        self.assertEqual(list(self.offering.learning_outcomes.order_by("code").values_list("code", "description")), [("LO1", "Grow a tree"), ("LO3", "Cut a tree")])

    def test_file_is_renamed_and_replaced(self):
        file = CourseFile.objects.create(offering=self.offering, kind="syllabus", name="a.pdf", content_type="application/pdf", size=5, data=b"%PDF-")
        url = reverse("file_edit", args=[file.pk])
        self.client.post(url, {"name": "Week plan.pdf", "kind": "material"})
        file.refresh_from_db()
        self.assertEqual((file.name, file.kind), ("Week plan.pdf", "material"))
        self.client.post(url, {"name": "Notes", "kind": "material", "file": SimpleUploadedFile("b.txt", b"hello")})
        file.refresh_from_db()
        self.assertEqual((file.name, bytes(file.data)), ("Notes.txt", b"hello"))
        self.assertEqual(self.client.post(url, {"name": "Notes", "kind": "syllabus"}).status_code, 400)
