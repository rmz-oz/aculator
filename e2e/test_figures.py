"""The figures on the sign-in page, the head's page and the class report, in a real browser."""

from io import StringIO
from unittest import skipUnless

from django.core.management import call_command
from django.db.models import Count
from django.test import tag
from django.urls import reverse

from grading.models import Assessment, CourseOffering

from .test_a11y import AccessibilityTests, sync_playwright

if sync_playwright:
    from playwright.sync_api import expect


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
class FigureTests(AccessibilityTests):
    """Only its own tests: the inherited ones run in test_a11y."""

    def test_map_isolates_a_course_and_switches_term(self):
        # Five students leave no course with enough scores for a line.
        call_command("demo_data", "--clean", students=60, stdout=StringIO())
        self.sign_in_as("Head of department")
        lines = self.page.locator(".map-lines path")
        self.page.locator(".switch a[href='#outcomes']").click()
        self.page.locator("#map-title").click()
        self.page.locator("#outcome-map").scroll_into_view_if_needed()
        expect(lines.first).to_be_attached()
        self.page.locator("[data-map-term]").nth(-2).click()
        expect(self.page.locator("[data-map-term]").nth(-2)).to_have_attribute("aria-pressed", "true")
        self.page.locator("a.map-course[href]").first.focus()
        expect(self.page.locator(".map-marks text").first).to_be_visible()
        self.check("head's map")

    def test_moving_the_threshold_recounts_the_share(self):
        self.sign_in_as("Head of department")
        for offering in CourseOffering.objects.order_by("term__year", "pk"):
            self.page.goto(self.live_server_url + reverse("course_report", args=[offering.pk]))
            if self.page.locator("#spread-threshold").count():
                break
        slider = self.page.locator("#spread-threshold")
        slider.fill("0")
        expect(self.page.locator(".spread-share").first).to_have_text("100%")
        slider.fill("100")
        expect(self.page.locator("output[for=spread-threshold]")).to_have_text("100")
        expect(self.page.locator(".spread-share").first).not_to_have_text("100%")
        self.check("class spread")

    def test_projector_page(self):
        self.sign_in_as("Instructor")
        final = Assessment.objects.filter(offering__instructors__username="demo_instructor", name="Final").annotate(
            students=Count("offering__enrollments")).order_by("-students").first()
        self.page.goto(self.live_server_url + reverse("scan_start", args=[final.pk]))
        self.page.goto(self.page.url.rstrip("/") + "/stage/")
        expect(self.page.locator("main")).to_be_visible()
        self.check("projector")


for name in [n for n in dir(AccessibilityTests) if n.startswith("test_")]:
    setattr(FigureTests, name, None)
del AccessibilityTests
