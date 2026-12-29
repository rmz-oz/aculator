"""What the calculator shows on each page (#40). The words beside it say the same."""

import json

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from .models import Assessment
from .test_department import DepartmentOverviewTests
from .views import _calculator_for, _import_page


def change(code, old, new):
    size = f"{abs(float(new) - float(old)):.1f}"
    return {"code": code, "old": old, "new": new, "size": size, "up": float(new) > float(old)}


@override_settings(PO_TARGET="70")
class ProfileCalculatorTests(TestCase):
    def setUp(self):
        # A page another test opened in Turkish leaves its language, and its decimal comma, behind.
        self.enterContext(translation.override("en"))

    def test_nothing_moved_shows_nothing(self):
        self.assertEqual(_calculator_for([], {}), "")

    def test_a_met_outcome_comes_before_a_bigger_change(self):
        moved = [change("PO1", "40.0", "60.0"), change("PO3", "66.0", "74.2"), change("PO5", "90.0", "50.0")]
        shown = json.loads(_calculator_for(moved, {"PO1": False, "PO3": True, "PO5": False}))
        self.assertEqual((shown["label"], shown["from"], shown["text"]), ("PO3", "66.0", "74.2"))
        self.assertEqual((shown["from_tone"], shown["tone"], shown["hop"]), ("low", "good", True))
        self.assertEqual(shown["gain"], "+8.2")  # the apprentice shows the rise

    def test_no_hop_for_a_score_that_fell(self):
        shown = json.loads(_calculator_for([change("PO1", "90.0", "80.0")], {"PO1": True}))
        self.assertFalse(shown["hop"])
        self.assertEqual(shown["gain"], "−10.0")
        self.assertEqual(shown["tone"], "good")

    def test_red_while_a_component_is_below(self):
        """A PO is met only when each component is, whatever its own number says (#5)."""
        shown = json.loads(_calculator_for([change("PO1", "71.0", "75.0")], {"PO1": False}))
        self.assertEqual((shown["tone"], shown["hop"], shown["act"]), ("low", False, "hug"))

    def test_numbers_follow_the_language(self):
        with translation.override("tr"):
            self.assertEqual(json.loads(_calculator_for([change("PO1", "66.0", "74.2")], {}))["text"], "74,2")


class ImportCalculatorTests(TestCase):
    setUpTestData = classmethod(DepartmentOverviewTests.setUpTestData.__func__)

    def test_counts_the_students_with_a_grade_and_opens_the_reading(self):
        final = Assessment.objects.get(offering=self.weak_offering, name="Final")
        self.client.force_login(self.teacher)
        page = self.client.get(reverse("grade_import", args=[final.pk]))
        graded, enrolled = final.term_grades().count(), final.offering.enrollments.count()
        shown = json.loads(page.context["calculator"])
        self.assertEqual((shown["text"], shown["act"]), (f"{graded}/{enrolled}", ""))
        self.assertContains(page, f"{graded} of {enrolled} students have a grade.")
        self.assertContains(page, f'href="{reverse("scan_start", args=[final.pk])}"', count=1)

    def test_saved_grades_get_a_high_five(self):
        final = Assessment.objects.get(offering=self.weak_offering, name="Final")
        request = self.client.get(reverse("grade_import", args=[final.pk])).wsgi_request
        request.user = self.teacher
        self.assertContains(_import_page(request, final, saved_count=3), "&quot;act&quot;: &quot;five&quot;")

    def test_a_missing_page_looks_around(self):
        page = self.client.get("/no-such-page/")
        self.assertContains(page, '"act": "lost"', status_code=404)
        self.assertContains(page, "grading/calculator.js", status_code=404)
