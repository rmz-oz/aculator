"""axe-core runs against every page and fails on serious issues (#45).

Uses the demo role switcher (#46) to reach every role without hand-built
fixtures, then follows the same links a user would to reach the two chart
pages: the PO rings on the student profile and the slopegraph on the PO
detail page. Both already have a table view for screen readers and printing;
this is what keeps that true.
"""

import os
from io import StringIO
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command
from django.test import override_settings, tag
from django.urls import reverse

from grading.access import grade_entry_offerings, report_offerings
from grading.demo import demo_user

from .test_flows import sync_playwright

if sync_playwright:
    from playwright.sync_api import expect

# Test only, so it lives here and not under static/, where collectstatic would ship it.
AXE_JS = (Path(__file__).parent / "vendor/axe-4.14.1.min.js").read_text()
# "serious" is the issue's own bar; "critical" is strictly worse and fails too.
FAILS_ON = {"serious", "critical"}


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(DEMO=True)
class AccessibilityTests(StaticLiveServerTestCase):
    viewport = (1280, 800)

    @classmethod
    def setUpClass(cls):
        # Playwright's sync API runs an event loop in this thread; Django refuses
        # ORM calls from such a thread unless this is set.
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        super().setUpClass()
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        super().tearDownClass()

    def setUp(self):
        # --clean: the realistic scenarios (#100) assume fake_data's default
        # 400 students; at 5 they can find too few candidates for a scenario
        # and crash (same as test_demo.py).
        call_command("demo_data", "--clean", students=5, stdout=StringIO())
        self.context = self.browser.new_context(viewport={"width": self.viewport[0], "height": self.viewport[1]})
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def check(self, label):
        """Run axe on the current page; fail with a readable report if anything serious turns up."""
        # axe has no reflow rule (WCAG 1.4.10): the page itself must not scroll sideways.
        overflow = self.page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        if overflow > 0:
            self.fail(f"{label} ({self.page.url}) is {overflow}px wider than a {self.viewport[0]}px screen")
        self.page.wait_for_load_state("networkidle")
        self.page.evaluate("() => document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
        self.page.add_script_tag(content=AXE_JS)
        results = self.page.evaluate("() => axe.run()")
        serious = [v for v in results["violations"] if v["impact"] in FAILS_ON]
        if not serious:
            return
        report = "\n".join(
            f"- [{v['impact']}] {v['id']}: {v['help']} ({len(v['nodes'])} element(s)) {v['helpUrl']}"
            for v in serious
        )
        self.fail(f"{label} ({self.page.url}):\n{report}")

    def sign_in_as(self, role_label):
        self.page.goto(self.live_server_url + reverse("login"))
        self.check("login page")
        self.page.get_by_role("group", name="Demo, sign in as").get_by_role("button", name=role_label).click()

    def test_login_page_before_signing_in(self):
        self.page.goto(self.live_server_url + reverse("login"))
        self.check("login page")

    def test_student_profile_and_po_detail(self):
        self.sign_in_as("Student")
        expect(self.page.get_by_role("heading", level=1)).to_be_visible()
        self.check("student profile")

        # The first PO that has a real score, not "thin" or missing evidence.
        scored = self.page.locator(".outcome a.score").first
        scored.click()
        # On a narrow screen the chart gives way to a note; the tables stay.
        expect(self.page.locator("#slope:visible, .slope-narrow:visible").first).to_be_visible()
        self.check("PO detail")

    def test_instructor_home_report_and_import(self):
        self.sign_in_as("Instructor")
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Your courses")
        self.check("instructor home")

        self.page.get_by_role("link", name="report", exact=False).first.click()
        expect(self.page.get_by_role("heading", level=1)).to_be_visible()
        self.check("course report")

        self.page.go_back()
        self.page.get_by_role("link", name="Import grades for", exact=False).first.click()
        self.check("grade import")

    def test_alms_import_preview(self):
        offering = grade_entry_offerings(demo_user("instructor")).filter(
            assessments__isnull=False, enrollments__isnull=False,
        ).distinct().first()
        assessment = offering.assessments.order_by("pk").first()
        students = list(offering.enrollments.values_list("student__username", flat=True))
        items = [{
            "id": "410",
            "name": "Midterm Exam",
            "max_score": str(assessment.max_score),
            "grades": [{"student_number": number, "score": "1"} for number in students] + [
                {"student_number": "20999999", "score": "1"},
            ],
        }]
        self.sign_in_as("Instructor")
        with (
            override_settings(ALMS_GRADEBOOK_LOADER="grading.alms.load_gradebook"),
            patch("grading.views.import_string", return_value=lambda offering: items),
        ):
            self.page.goto(self.live_server_url + reverse("alms_grade_import", args=[offering.pk]))
            self.check("ALMS import")
            self.page.get_by_label("Midterm Exam", exact=False).select_option(str(assessment.pk))
            self.page.get_by_role("button", name="Preview changes").click()
            expect(self.page.get_by_role("button", name="Confirm and save")).to_be_visible()
            self.check("ALMS import preview")

    def test_profile_and_po_detail_opened_from_the_report(self):
        # The report links each student to their profile; the head and the
        # instructor see a different set of courses there than the student.
        for slug, role in (("instructor", "Instructor"), ("head", "Head of department")):
            with self.subTest(role=role):
                self.sign_in_as(role)
                # A report with graded students: with only five fake students
                # the first one on the start page can be empty.
                offering = (
                    report_offerings(demo_user(slug))
                    .filter(enrollments__grades__isnull=False)
                    .order_by("pk")
                    .first()
                )
                self.page.goto(self.live_server_url + reverse("course_report", args=[offering.pk]))
                self.page.locator("tbody th a").first.click()
                expect(self.page.get_by_role("heading", level=1)).to_be_visible()
                self.check(f"student profile, {role}")
                self.page.locator(".outcome a.score").first.click()
                expect(self.page.locator("#slope:visible, .slope-narrow:visible").first).to_be_visible()
                self.check(f"PO detail, {role}")

    def test_head_home_and_report(self):
        self.sign_in_as("Head of department")
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Every course in the department")
        self.check("head home")

        self.page.get_by_role("link", name="report", exact=False).first.click()
        self.check("course report, head")

    def test_command_palette_with_the_keyboard_only(self):
        # Ctrl+K on any page, type, arrows, Enter (#53); axe runs with it open.
        self.sign_in_as("Head of department")
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Every course in the department")
        offering = report_offerings(demo_user("head")).select_related("course").order_by("pk").first()
        self.page.wait_for_load_state("load")
        self.page.keyboard.press("Control+k")
        expect(self.page.get_by_role("dialog")).to_be_visible()
        expect(self.page.get_by_role("combobox")).to_be_focused()
        self.page.keyboard.type(offering.course.code)
        expect(self.page.get_by_role("option").first).to_be_visible()
        self.check("command palette")
        self.page.keyboard.press("Escape")
        expect(self.page.get_by_role("dialog")).to_be_hidden()

        self.page.keyboard.press("Control+k")
        self.page.keyboard.type(offering.course.code)
        expect(self.page.get_by_role("option").first).to_have_attribute("aria-selected", "true")
        self.page.keyboard.press("Enter")
        self.page.wait_for_url("**/report/")
        expect(self.page.get_by_role("heading", level=1)).to_be_visible()

    def test_command_palette_for_a_student(self):
        self.sign_in_as("Student")
        expect(self.page.get_by_role("heading", level=1)).to_be_visible()
        self.page.wait_for_load_state("load")
        self.page.keyboard.press("Control+k")
        self.page.keyboard.type("PO")
        expect(self.page.get_by_role("option").first).to_be_visible()
        self.page.keyboard.press("ArrowDown")
        self.page.keyboard.press("ArrowUp")
        self.page.keyboard.press("Enter")
        self.page.wait_for_url("**/outcomes/**")
        expect(self.page.locator("#slope:visible, .slope-narrow:visible").first).to_be_visible()


class NarrowAccessibilityTests(AccessibilityTests):
    """The same pages at 320px, the width WCAG 1.4.10 (reflow) is defined at:
    tables scroll sideways here, and a scrolling region a keyboard cannot
    reach only shows up on a narrow screen."""

    viewport = (320, 800)
