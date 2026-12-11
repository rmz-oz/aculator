from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from aculator_engine import display

from .access import STUDENT
from .how_it_works import elif_example


class ElifExampleTests(SimpleTestCase):
    """The page's numbers are the guidelines' example (page 6), computed by the engine (#56)."""

    def setUp(self):
        self.e = elif_example("70")

    def test_matches_the_guidelines(self):
        self.assertEqual(self.e["lo1"], Decimal(86))
        self.assertEqual(display(self.e["lo2"]), Decimal("82.9"))
        self.assertEqual(display(self.e["po1"]), Decimal("85.0"))
        self.assertEqual(display(self.e["po2"]), Decimal("82.9"))

    def test_nothing_is_rounded_on_the_way(self):
        # Decision 0003: LO2 is carried exactly; rounded, it would give the brief's 84.
        self.assertEqual(self.e["lo2"], Decimal(116) / Decimal("1.4"))
        self.assertEqual((self.e["brief_lo2"], self.e["brief_po1"]), (82, 84))

    def test_contributions_add_up_to_the_po(self):
        total = self.e["midterm_to_po1"] + self.e["project_to_po1"]
        self.assertLess(abs(total - self.e["po1"]), Decimal("1e-20"))
        self.assertEqual(display(self.e["midterm_to_po1"]), Decimal("44.6"))
        self.assertEqual(display(self.e["project_to_po1"]), Decimal("40.4"))

    def test_met_is_the_engines_verdict(self):
        self.assertTrue(self.e["po1_met"] and self.e["po2_met"])
        # The target is compared with the exact score: PO1 84.95... is shown as 85.0 but misses 85.
        high = elif_example("85")
        self.assertFalse(high["po1_met"] or high["po2_met"])

    def test_second_course_is_weighted_by_ects(self):
        expected = (self.e["po1"] * 6 + 72 * 5) / 11
        self.assertLess(abs(self.e["po1_two_courses"] - expected), Decimal("1e-20"))
        self.assertEqual(display(self.e["po1_two_courses"]), Decimal("79.1"))


class HowItWorksPageTests(TestCase):
    def test_open_without_signing_in(self):
        response = self.client.get(reverse("how_it_works"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "From two grades to a program outcome.")
        self.assertContains(response, "= <strong class=\"po\">85.0</strong>", html=False)
        self.assertContains(response, 'aria-current="page">How it works</a>', html=False)
        self.assertContains(response, reverse("login"))

    @override_settings(PO_TARGET="85")
    def test_follows_the_configured_target(self):
        response = self.client.get(reverse("how_it_works"))
        self.assertContains(response, "target 85, not met", count=2)
        self.assertNotContains(response, "target 85, met")

    def test_sign_in_page_links_to_it(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, reverse("how_it_works"))

    def test_turkish(self):
        response = self.client.get(reverse("how_it_works"), HTTP_ACCEPT_LANGUAGE="tr")
        self.assertContains(response, "İki nottan bir program çıktısına.")
        self.assertContains(response, "85,0")
        self.assertNotContains(response, "85.0")
        self.assertContains(response, "hedef 70, karşılandı", count=2)

    def test_signed_in_student_is_sent_to_their_outcomes(self):
        user = get_user_model().objects.create_user(username="elif")
        user.groups.add(Group.objects.get_or_create(name=STUDENT)[0])
        self.client.force_login(user)
        response = self.client.get(reverse("how_it_works"))
        self.assertContains(response, "Open your outcomes")
        self.assertNotContains(response, "Sign in to see your own")
