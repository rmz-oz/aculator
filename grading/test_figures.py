"""The figures' data agrees with the tables beside them."""

import json
import re
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from .models import Course
from .test_department import CourseThresholdTests


def embedded(page, name):
    found = re.search(rf'<script id="{name}" type="application/json">(.*?)</script>', page.content.decode(), re.DOTALL)
    return json.loads(found[1]) if found else None


class FigureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        CourseThresholdTests.setUpTestData.__func__(cls)

    def test_map_holds_the_means_of_the_overview(self):
        self.client.force_login(self.head)
        page = self.client.get(reverse("home"))
        [entry] = embedded(page, "outcome-map-data")
        self.assertEqual([(c["code"], c["scores"]) for c in entry["courses"]], [("OKAY", [None, 92.5]), ("WEAK", [52.5, None])])
        shown = [row["cells"][0]["value"] for row in page.context["department"]["rows"]]
        self.assertEqual([Decimal(str(o["mean"])) for o in entry["outcomes"]], shown)

    def test_an_instructor_gets_no_map(self):
        self.client.force_login(self.teacher)
        self.assertIsNone(embedded(self.client.get(reverse("home")), "outcome-map-data"))

    def test_spread_starts_at_the_course_threshold(self):
        Course.objects.filter(code="WEAK").update(threshold=53)
        self.client.force_login(self.teacher)
        page = self.client.get(reverse("course_report", args=[self.weak_offering.pk]))
        data = embedded(page, "spread-data")
        self.assertEqual(data["target"], 53)
        scores = data["po"][0]["scores"]
        self.assertEqual(sorted(scores), [50, 51, 52, 53, 54, 55])
        self.assertEqual([Decimal(100 * sum(s >= 53 for s in scores)) / len(scores)], page.context["po_class_share"])

    def test_no_spread_from_single_assessments(self):
        self.client.force_login(self.head)
        offering = Course.objects.get(code="OKAY").offerings.get()
        self.assertIsNone(embedded(self.client.get(reverse("course_report", args=[offering.pk])), "spread-data"))
