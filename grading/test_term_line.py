"""The line of assessments that opens a course's report, and its next job."""

import re
from datetime import date
from itertools import pairwise

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from .models import Assessment
from .term_line import _places, term_line
from .test_department import DepartmentOverviewTests

TODAY = date(2026, 12, 28)


class TermLineTests(TestCase):
    setUpTestData = classmethod(DepartmentOverviewTests.setUpTestData.__func__)

    def works(self, *days):
        self.weak_offering.assessments.all().delete()
        return [Assessment.objects.create(offering=self.weak_offering, name=name, held_on=day, percent=share) for name, day, share in days]

    def line(self, works, marked=(), students=3):
        rows = [{"raw_cells": [{"state": "score" if w in marked else "missing"} for w in works]} for _ in range(students)]
        return term_line(works, [70 if w in marked else None for w in works], rows, TODAY)

    def test_the_heaviest_paper_without_marks_is_the_job(self):
        homework, midterm, final = works = self.works(
            ("Assignment 1", date(2026, 12, 20), 5), ("Midterm", date(2026, 12, 14), 35), ("Final", None, 45))
        line = self.line(works)
        self.assertEqual([s["work"].name for s in line["stops"]], ["Midterm", "Assignment 1", "Final"])
        self.assertEqual(line["job"]["says"], "3 Midterm papers are waiting for their marks")
        self.assertTrue(line["job"]["phone"])
        line = self.line(works, marked=[midterm])
        self.assertEqual((line["job"]["says"], line["job"]["phone"]), ("Assignment 1 has no marks yet", ""))
        self.assertEqual(self.line(works, marked=[midterm, homework])["job"]["says"], "Final has no date yet")
        self.assertEqual(self.line(works, marked=works)["job"]["work"], final)
        self.assertIsNone(self.line([]))

    def test_places_stay_on_the_line_and_apart(self):
        for days in ([date(2026, 12, 14)] * 3 + [None], [None, None], [date(2026, 10, 1), date(2026, 12, 27), date(2026, 12, 28), date(2026, 12, 29)],
                     [date(2027, 1, 4)], [date(2020, 1, 1), date(2020, 1, 2)]):
            stops = [{"day": day} for day in days]
            now = _places(stops, TODAY)
            places = [s["at"] for s in stops]
            self.assertTrue(all(0 <= p <= 100 for p in places), places)
            self.assertTrue(all(b - a >= 80 / len(days) - 0.01 for a, b in pairwise(places)), places)
            self.assertTrue(now is None or 0 <= now <= 100)
        self.assertIsNone(now)  # a term long over has no today

    def test_only_the_instructor_sees_jobs(self):
        page = reverse("course_report", args=[self.weak_offering.pk])
        work = self.weak_offering.assessments.first()
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(page), f'href="{reverse("grade_import", args=[work.pk])}"')
        self.client.force_login(self.head)
        self.assertNotContains(self.client.get(page), "term-line")

    def test_the_stops_have_their_places_in_turkish_too(self):
        works = self.works(("Midterm", date(2026, 12, 14), 35), ("Assignment 1", date(2026, 12, 20), 5), ("Final", None, 45))
        self.client.force_login(self.weak_offering.instructors.first())
        self.client.cookies["django_language"] = "tr"
        self.addCleanup(translation.activate, translation.get_language())
        page = self.client.get(reverse("course_report", args=[works[0].offering_id])).content.decode()
        self.assertEqual(len(re.findall(r'<li style="left: \d+\.\d\d%"', page)), 3)
