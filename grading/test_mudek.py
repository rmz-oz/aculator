"""The head's MÜDEK page: what is ready, the evidence, the rules, the requests to instructors, and what Ada gets of it."""

import json
from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.test import override_settings
from django.urls import reverse
from openpyxl import load_workbook

from . import agent, graduates, marksheet, mudek, parts, readiness, test_department
from .materialized_views import refresh_materialized_views
from .models import (
    Assessment,
    Course,
    CourseOffering,
    Enrollment,
    HeadRequest,
    POAction,
    POComponent,
    ProgramOutcome,
    Term,
)
from .services import department_po_scores, student_component_scores, student_po_report


class MudekTests(test_department.DepartmentOverviewTests):
    """On the department of test_department: PO1 is low in WEAK, PO2 is fine in OKAY."""

    # Its own tests run in their own class.
    for name in [name for name in dir(test_department.DepartmentOverviewTests) if name.startswith("test_")]:
        locals()[name] = None
    del name

    def found(self):
        return readiness.readiness(self.head)

    def check(self, key):
        return next(c for c in self.found()["checks"] if c["key"] == key)

    def rule(self, key):
        found = self.found()
        return next(r for r in mudek.rules(found, readiness.trail(found["rows"], found["covered"])) if r["key"] == key)

    def test_an_outcome_nobody_measures_is_missing(self):
        self.assertTrue(self.check("measured")["ready"])
        ProgramOutcome.objects.create(code="PO11", description="Society")
        self.assertIn("PO11", self.check("measured")["said"])

    def test_a_low_outcome_needs_an_action(self):
        self.assertEqual([g["text"][:3] for g in self.check("actions")["gaps"]], ["PO1"])
        POAction.objects.create(program_outcome=self.weak, text="Extra lab", score_then=Decimal("50.0"), updated_by=self.head)
        self.assertTrue(self.check("actions")["ready"])
        self.assertEqual(self.found()["loop"][0]["moved"], Decimal("2.5"))
        self.assertTrue(self.rule("loop")["ready"])

    def test_the_evidence_goes_down_to_the_question(self):
        final = Assessment.objects.get(offering=self.weak_offering)
        final.questions = [{"name": "1", "points": 50, "los": {"LO1": 1}}, {"name": "2", "points": 50, "los": {}}]
        final.save()
        found = self.found()
        course = readiness.trail(found["rows"], found["covered"])[0]["courses"][0]
        self.assertEqual((course["offering"], course["mean"], course["low"], course["students"]), (self.weak_offering, Decimal("52.5"), True, 6))
        self.assertEqual(course["los"][0]["works"], [{"name": "Final", "questions": ["1"]}])

    def test_an_elective_and_the_early_years_are_noticed(self):
        self.assertTrue(self.rule("electives")["ready"])
        Course.objects.filter(code="WEAK").update(is_elective=True, code="CSE491")
        self.assertIn("CSE491 (PO1)", self.rule("electives")["here"])
        self.assertIn("PO1", self.check("sources")["said"])

    def test_every_instructor_gets_only_their_own_gaps(self):
        Assessment.objects.create(offering=self.weak_offering, name="Quiz", max_score=Decimal(100), held_on=date(2026, 9, 1))
        letters = self.found()["letters"]
        self.assertEqual([x["name"] for x in letters], ["teacher"])
        self.assertIn("WEAK Quiz", letters[0]["text"])
        bare = CourseOffering.objects.create(course=Course.objects.create(code="NEW", name="New", ects=5), term=Term.objects.get())
        self.assertEqual(self.check("teachers")["gaps"][0]["offering"], bare)
        self.assertNotIn("NEW", self.found()["letters"][0]["text"])

    def test_the_request_waits_until_it_is_done(self):
        self.client.force_login(self.head)
        send = reverse("requests_send")
        self.client.post(send, {"to": self.teacher.pk, "text": "Please add the marks"})
        self.client.post(send, {"to": self.teacher.pk, "text": "Please add the quiz"})
        ask = HeadRequest.objects.get()
        self.assertEqual((ask.text, ask.sent_by), ("Please add the quiz", self.head))
        self.assertEqual(self.client.post(send, {"to": "x", "text": "a"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("request_done", args=[ask.pk])).status_code, 404)
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(reverse("home") + "?view=skills"), "Please add the quiz")
        self.assertEqual(self.client.post(send, {"to": self.teacher.pk, "text": "a"}).status_code, 404)
        self.client.post(reverse("request_done", args=[ask.pk]))
        self.assertIsNotNone(HeadRequest.objects.get().done_at)

    def test_only_the_head_opens_the_page(self):
        self.client.force_login(self.head)
        page = self.client.get(reverse("mudek"))
        self.assertContains(page, "Ready")
        self.assertContains(page, mudek.REPORT.replace("&", "&amp;"))
        self.assertContains(page, 'aria-current="page">MÜDEK')
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse("mudek")).status_code, 404)
        self.assertNotContains(self.client.get(reverse("home")), "MÜDEK</a>")

    def test_ada_gets_the_gaps_and_no_name(self):
        self.teacher.first_name = "Nermin"
        self.teacher.save()
        POAction.objects.create(program_outcome=self.weak, text="Extra lab", updated_by=self.head)
        facts = json.dumps(agent.visit_facts(self.head), ensure_ascii=False)
        self.assertIn("missing_most_important_first", facts)
        self.assertIn("3.2.2.9", facts)
        self.assertNotIn("Nermin", facts)
        self.assertNotIn("weak0", facts)

    @override_settings(CLAUDE_API_KEY="test")
    def test_ada_words_an_action_and_the_press_saves_it(self):
        said = {"answer": "Try this.", "says": "PO1", "language": "en", "message": {"subject": "", "body": ""}, "action": {"code": "po1", "text": "A second lab in WEAK"}}
        with patch.object(agent, "_claude", return_value=said):
            answer = agent.look(self.head, "What should we do about PO1?")
            self.assertNotIn("changes", agent.look(self.teacher, "What about PO1?"))
        self.assertFalse(POAction.objects.exists())
        token = {"token": answer["changes"][0]["token"]}
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.post(reverse("calendar_change"), token).status_code, 404)
        self.client.force_login(self.head)
        self.client.post(reverse("calendar_change"), token)
        action = POAction.objects.get()
        self.assertEqual((action.text, action.score_then), ("A second lab in WEAK", Decimal("52.5")))

    def split(self, code="PO1"):
        return next(o for o in self.found()["split"] if o["po"].code == code)

    def test_an_outcome_is_scored_by_its_parts(self):
        ProgramOutcome.objects.filter(pk=self.weak.pk).update(code="PO7")
        self.weak.refresh_from_db()
        self.client.force_login(self.head)
        whole = department_po_scores()["PO7"]
        self.assertFalse(self.split("PO7")["split"])
        self.assertIn("PO7", self.rule("parts")["here"])
        self.client.post(reverse("parts_save"), {"po": "PO7"})
        refresh_materialized_views()
        self.assertEqual([(p["text"], p["mean"]) for p in self.split("PO7")["parts"]], [("Speaking", Decimal("52.5")), ("Writing", Decimal("52.5"))])
        self.assertEqual(department_po_scores()["PO7"], whole)  # splitting alone moves nobody's score
        lo = self.split("PO7")["los"][0]["id"]
        self.client.post(reverse("parts_save"), {"po": "PO7", f"lo-{lo}": ["", "b"]})
        refresh_materialized_views()
        self.assertEqual([p["mean"] for p in self.split("PO7")["parts"]], [None, Decimal("52.5")])
        self.assertIn("PO7.a", self.rule("parts")["here"])
        student = self.weak_offering.enrollments.first().student
        self.assertFalse(student_po_report(student, 10)["PO7"]["met"])
        marksheet.save_levels(self.weak_offering, {"PO7": {"LO1": 2}})
        refresh_materialized_views()
        self.assertEqual([p["mean"] for p in self.split("PO7")["parts"]], [None, Decimal("52.5")])  # a new level keeps the part
        self.client.post(reverse("parts_save"), {"po": "PO7", "join": "1"})
        refresh_materialized_views()
        self.assertFalse(self.split("PO7")["split"])
        self.assertEqual(department_po_scores()["PO7"], whole)

    def test_the_parts_agree_with_the_students_own_scores(self):
        student = self.weak_offering.enrollments.first().student
        mine = parts.student_parts([student.pk])[student.pk]
        named = {(c.program_outcome.code, c.code): mine[c.pk] for c in POComponent.objects.filter(pk__in=mine)}
        self.assertEqual(named, student_component_scores(student))

    @override_settings(SCORE_CHANGE_EMAIL=True, WEAK_PO_EMAIL=True)
    def test_splitting_writes_to_nobody(self):
        ProgramOutcome.objects.filter(pk=self.weak.pk).update(code="PO7")
        self.weak.refresh_from_db()
        connection.run_on_commit.clear()  # what the set-up left waiting
        with self.captureOnCommitCallbacks(execute=True), patch("grading.score_changes.after_response") as later, patch("grading.score_changes.send_after_response") as send:
            parts.save(self.weak, {})
        later.assert_not_called()
        send.assert_not_called()

    def test_the_graduating_class(self):
        self.client.force_login(self.head)
        self.assertFalse(self.rule("students")["ready"])
        one, two = [e.student for e in self.weak_offering.enrollments.all()[:2]]
        for student in (one, two):
            student.groups.add(Group.objects.get_or_create(name="Student")[0])
        answer = self.client.post(reverse("graduates_save"), {"student": [one.pk, self.teacher.pk], "add": f"{two.username}, 999"})
        self.assertIn("unknown=999", answer["Location"])
        found = graduates.graduates()
        self.assertTrue(found["saved"])
        self.assertEqual([s["student"] for s in found["students"]], sorted([one, two], key=lambda s: s.username))
        book = load_workbook(BytesIO(self.client.get(reverse("graduates_excel")).content))
        self.assertEqual((len(book.sheetnames), book.worksheets[0]["A2"].value), (2, found["students"][0]["student"].username))
        self.assertEqual(book.worksheets[0]["C2"].value, float(found["students"][0]["cells"][0]["score"]))
        facts = json.dumps(agent.visit_facts(self.head))
        self.assertNotIn(one.username, facts)
        self.assertContains(self.client.get(reverse("mudek") + "?unknown=999"), "No student here has the number 999.")

    def test_the_guess_is_who_started_four_years_ago_or_takes_a_last_year_course(self):
        now = self.weak_offering.term
        self.assertEqual(graduates.graduates()["students"], [])
        old = Term.objects.create(year=graduates.class_year() - 4, season="fall")
        long_here = self.weak_offering.enrollments.first().student
        Enrollment.objects.create(student=long_here, offering=CourseOffering.objects.create(course=self.weak_offering.course, term=old))
        last = CourseOffering.objects.create(course=Course.objects.create(code="CSE401", name="Project", ects=5), term=now)
        senior = Enrollment.objects.create(student=get_user_model().objects.create_user("senior"), offering=last).student
        self.assertEqual({s["student"] for s in graduates.graduates()["students"]}, {long_here, senior})

    def test_only_the_head_changes_parts_and_the_class(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.post(reverse("parts_save"), {"po": "PO1"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("graduates_save")).status_code, 404)
        self.assertEqual(self.client.get(reverse("graduates_excel")).status_code, 404)
