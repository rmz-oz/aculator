"""The weekly plans and what Claude is told about them (plan.py)."""

import json
from datetime import date, timedelta
from io import StringIO
from itertools import pairwise
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from . import plan
from .board import board
from .demo import DEMO_HEAD, DEMO_INSTRUCTOR, DEMO_STUDENT, ensure_demo_plans
from .models import CourseOffering, PlanItem
from .test_ring import claude_says

MONDAY = date(2026, 12, 28)
FINALS = ["ATA101", "CSE411", "CSE301", "CSE415"]


class PlanTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("demo_data", "--clean", students=5, stdout=StringIO())
        cls.added = ensure_demo_plans()
        PlanItem.objects.create(offering=CourseOffering.objects.get(course__code="CSE331", term__year=2026), kind="homework",
                                title="Assignment 4", title_tr="Ödev 4", date=date(2026, 12, 29))
        users = get_user_model().objects
        cls.student, cls.doruk, cls.head = (
            users.get(username=name) for name in (DEMO_STUDENT, DEMO_INSTRUCTOR, DEMO_HEAD))

    def setUp(self):
        cache.clear()

    def courses(self, user):
        return [c["course"][:6] for c in plan.facts(user, MONDAY)["courses"]]

    def test_three_plans_once(self):
        self.assertEqual(self.added, ["CSE311", "CSE321", "CSE412", *FINALS])  # the syllabus of CSE331 is uploaded in the demo
        items = PlanItem.objects.count()
        self.assertEqual(ensure_demo_plans(), [])
        self.assertEqual(PlanItem.objects.count(), items)

    def test_every_lecture_is_a_week_after_the_last_one(self):
        for offering in CourseOffering.objects.filter(plan__isnull=False).distinct():
            days = list(offering.plan.filter(kind="lecture").order_by("week").values_list("week", "date"))
            self.assertEqual([week for week, _day in days], list(range(1, len(days) + 1)))
            for (_w, a), (_v, b) in pairwise(days):
                self.assertEqual(b - a, timedelta(days=7))

    def test_each_person_sees_their_own_courses(self):
        self.assertEqual(sorted(self.courses(self.student)), sorted(["CSE311", "CSE321", "CSE331", "CSE412", *(code[:6] for code in FINALS)]))
        self.assertEqual(sorted(self.courses(self.doruk)), ["CSE311", "CSE321", "CSE331"])
        self.assertEqual(sorted(self.courses(self.head)), sorted(["CSE311", "CSE321", "CSE331", "CSE412", *(code[:6] for code in FINALS)]))
        stranger = get_user_model().objects.get(username="fake_student_0002")
        self.assertIsNone(plan.facts(stranger, MONDAY))

    def test_the_week_and_the_days(self):
        facts = plan.facts(self.doruk, MONDAY)
        self.assertEqual((facts["today"], facts["week_of_term"]), ("Monday 28 December 2026", 15))
        eda = next(c["plan"] for c in facts["courses"] if c["course"].startswith("CSE331"))
        self.assertIn("Tuesday 29 December (tomorrow, this week): homework: Assignment 4 / Ödev 4", eda)
        self.assertEqual(plan.week_of(CourseOffering.objects.filter(plan__isnull=False).first().term, date(2026, 9, 22)), 1)

    def test_study_week_and_the_finals(self):
        term = CourseOffering.objects.filter(plan__isnull=False).first().term
        self.assertIsNone(plan.period(term, date(2026, 12, 27)))
        self.assertEqual(plan.period(term, MONDAY), ("study", date(2027, 1, 4)))
        self.assertEqual(plan.period(term, date(2027, 1, 4)), ("finals", date(2027, 1, 12)))
        self.assertIsNone(plan.period(term, date(2027, 1, 13)))
        for user in (self.student, self.doruk):
            self.assertIn("study week", plan.facts(user, MONDAY)["period"])
        found = board(self.student, MONDAY)
        self.assertIn("4 January", found["period"])
        self.assertEqual([t["date"] for t in found["tasks"] if "Final" in t["text"]], ["2027-01-04", "2027-01-07", "2027-01-11", "2027-01-12"])

    def test_no_plan_long_after_the_term(self):
        self.assertIsNone(plan.facts(self.head, date(2027, 7, 1)))

    def test_homework_is_not_given_after_it_is_due(self):
        item = PlanItem(offering=CourseOffering.objects.first(), kind="homework", title="A", date=MONDAY, given_on=MONDAY + timedelta(days=1))
        with self.assertRaises(ValidationError):
            item.clean()

    @override_settings(CLAUDE_API_KEY="test")
    def test_claude_gets_the_calendar_and_no_names(self):
        for user, about in ((self.student, "a student"), (self.doruk, "an instructor"), (self.head, "the head of department")):
            with self.subTest(about=about), patch("anthropic.Anthropic") as client, patch("grading.plan.timezone.localdate", return_value=MONDAY):
                create = client.return_value.beta.messages.create
                create.return_value = claude_says("Yarın Ödev 4 var.", ())
                self.client.force_login(user)
                answer = self.client.post(reverse("ask"), {"question": "Yarın ne var?"}).json()
                self.assertEqual(answer["text"], "Yarın Ödev 4 var.")
                sent = json.dumps(create.call_args.kwargs, ensure_ascii=False)
                self.assertIn("Assignment 4 / Ödev 4", sent)
                self.assertIn(about, sent)
                for private in ("Esin", "Doruk", "Ahmet", "fake_student"):
                    self.assertNotIn(private, sent)
