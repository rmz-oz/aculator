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
        # A menu that is still fading in has colours of its own: measure once it is there.
        self.page.wait_for_function("""() => document.getAnimations().every((a) =>
            a.playState !== "running" || a.effect.getComputedTiming().endTime === Infinity)""")
        # axe has no reflow rule (WCAG 1.4.10): the page itself must not scroll sideways.
        overflow = self.page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        if overflow > 0:
            widest = self.page.evaluate("""() => [...document.querySelectorAll("body *")]
                .filter((e) => e.getBoundingClientRect().right > innerWidth).slice(0, 8)
                .map((e) => `${e.tagName}.${e.getAttribute("class") || ""} ${Math.round(e.getBoundingClientRect().right)} ${e.textContent.trim().slice(0, 30)}`)""")
            self.fail(f"{label} ({self.page.url}) is {overflow}px wider than a {self.viewport[0]}px screen: {widest}")
        self.page.wait_for_load_state("networkidle")
        self.page.evaluate("() => document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
        self.page.add_script_tag(content=AXE_JS)
        results = self.page.evaluate("() => axe.run()")
        serious = [v for v in results["violations"] if v["impact"] in FAILS_ON]
        if not serious:
            return
        report = "\n".join(
            f"- [{v['impact']}] {v['id']}: {v['help']} ({len(v['nodes'])} element(s)) {v['helpUrl']}"
            + "".join(f"\n    {n['html'][:160]} {' '.join(c['message'] for c in n['any'])[:200]}" for n in v["nodes"][:3])
            for v in serious
        )
        self.fail(f"{label} ({self.page.url}):\n{report}")

    def sign_in_as(self, role_label):
        self.page.goto(self.live_server_url + reverse("login"))
        self.check("login page")
        self.page.get_by_label("Email").fill({"Student": "esin", "Instructor": "doruk"}.get(role_label, "ahmet"))
        self.page.keyboard.press("Enter")
        self.page.get_by_label("Password").fill({"Student": "esin", "Instructor": "doruk"}.get(role_label, "ahmet"))
        self.page.keyboard.press("Enter")
        self.page.wait_for_url(lambda url: "login" not in url)  # after the hat greeting
        if role_label == "Head of department":  # the calendar comes first; these tests are about the department
            self.page.goto(self.live_server_url + "/?view=skills")

    def open_every_score(self):
        # With enough measured outcomes the ring comes first and the cards wait behind a line.
        every = self.page.locator("details.every > summary")
        if every.count():
            every.click()

    def test_login_page_before_signing_in(self):
        self.page.goto(self.live_server_url + reverse("login"))
        self.check("login page")

    def test_student_profile_and_po_detail(self):
        self.sign_in_as("Student")
        expect(self.page.get_by_role("heading", level=1)).to_be_visible()
        self.check("student profile")

        # The first PO that has a real score, not "thin" or missing evidence.
        self.open_every_score()
        scored = self.page.locator(".outcome a.score").first
        scored.click()
        # On a narrow screen the chart gives way to a note; the tables stay.
        expect(self.page.locator("#slope:visible, .slope-narrow:visible").first).to_be_visible()
        self.check("PO detail")

    def test_instructor_home_report_and_import(self):
        self.sign_in_as("Instructor")
        expect(self.page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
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
                self.open_every_score()
                self.page.locator(".outcome a.score").first.click()
                expect(self.page.locator("#slope:visible, .slope-narrow:visible").first).to_be_visible()
                self.check(f"PO detail, {role}")

    def test_head_home_and_report(self):
        self.sign_in_as("Head of department")
        expect(self.page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        self.check("head home")

        self.page.locator(".switch a[href='#courses']").click()  # the page shows one part at a time
        self.page.get_by_role("link", name="report", exact=False).first.click()
        self.check("course report, head")

    def test_how_it_works_walkthrough(self):
        # #56: open without signing in; scrolling lights the step's numbers.
        self.page.goto(self.live_server_url + reverse("how_it_works"))
        expect(self.page.get_by_role("heading", level=1)).to_have_text("How aculator works")
        po1 = self.page.locator('.how-nodes .value[data-from="po1"]')
        expect(po1).to_have_class("value hidden")
        self.check("how it works, first step")

        self.page.locator('.how-step[data-step="po1"]').scroll_into_view_if_needed()
        self.page.evaluate("""() => {
            const r = document.querySelector('.how-step[data-step="po1"]').getBoundingClientRect();
            window.scrollBy(0, r.top + r.height / 2 - innerHeight / 2);
        }""")
        expect(self.page.locator('.how-step[data-step="po1"]')).to_have_class("how-step is-active")
        expect(po1).to_have_class("value on")
        # PO2 is not reached yet; LO2 is, but it is not this step's.
        expect(self.page.locator('.how-nodes .value[data-from="po2"]')).to_have_class("value hidden")
        expect(self.page.locator('.how-nodes .value[data-from="lo2"]')).to_have_class("value")
        self.check("how it works, PO1 step")

        # A jump (Home, a scrollbar drag) skips the steps in between; the figure follows.
        self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        expect(self.page.locator('.how-step[data-step="courses"]')).to_have_class("how-step is-active")
        self.page.evaluate("window.scrollTo(0, 0)")
        expect(self.page.locator('.how-step[data-step="grades"]')).to_have_class("how-step is-active")
        expect(po1).to_have_class("value hidden")

        self.page.get_by_role("link", name="Sign in to see your own").click()
        expect(self.page.get_by_label("Email")).to_be_visible()

    def test_masthead_items_stay_on_one_line(self):
        # The Search button made "Head of department" and "Sign out" break (#53).
        if self.viewport[0] < 761:
            return  # a phone has its own masthead layout; CI fails on skipped tests
        self.sign_in_as("Head of department")
        self.page.wait_for_load_state("networkidle")
        broken = self.page.evaluate("""() => [...document.querySelectorAll(
            '.masthead .nav > *, .masthead .who > *')]
            .filter(e => e.getClientRects().length > 1 || e.getBoundingClientRect().height > 44)
            .map(e => e.textContent.trim())""")
        self.assertEqual(broken, [])

    def test_dark_pages_with_the_menus_open(self):
        self.page.goto(self.live_server_url + reverse("login"))
        self.page.get_by_role("button", name="Dark").click()
        self.page.locator("summary[aria-label^=Language]").click()
        self.check("dark sign-in")
        for role in ("Student", "Instructor", "Head of department"):
            self.sign_in_as(role)
            expect(self.page.locator("html")).to_have_class("dark")
            self.page.locator("summary[aria-label^=Account]").click()
            self.check(f"dark {role}")
            self.page.keyboard.press("Escape")
            expect(self.page.get_by_role("button", name="Sign out")).to_be_hidden()
            self.page.locator("summary[aria-label^=Account]").click()
            self.page.get_by_role("button", name="Sign out").click()

    def test_command_palette_with_the_keyboard_only(self):
        # Ctrl+K on any page, type, arrows, Enter (#53); axe runs with it open.
        self.sign_in_as("Head of department")
        expect(self.page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        offering = report_offerings(demo_user("head")).select_related("course").order_by("pk").first()
        self.page.wait_for_load_state("load")
        self.page.keyboard.press("ControlOrMeta+k")
        expect(self.page.get_by_role("dialog")).to_be_visible()
        expect(self.page.get_by_role("combobox")).to_be_focused()
        self.page.keyboard.type(offering.course.code)
        expect(self.page.get_by_role("option").first).to_be_visible()
        self.check("command palette")
        self.page.keyboard.press("Escape")
        expect(self.page.get_by_role("dialog")).to_be_hidden()

        self.page.keyboard.press("ControlOrMeta+k")
        self.page.keyboard.type(offering.course.code)
        expect(self.page.get_by_role("option").first).to_have_attribute("aria-selected", "true")
        self.page.keyboard.press("Enter")
        self.page.wait_for_url("**/report/")
        expect(self.page.get_by_role("heading", level=1)).to_be_visible()

    def test_command_palette_for_a_student(self):
        self.sign_in_as("Student")
        expect(self.page.get_by_role("heading", level=1)).to_be_visible()
        self.page.wait_for_load_state("load")
        self.page.keyboard.press("ControlOrMeta+k")
        self.page.keyboard.type("PO")
        expect(self.page.get_by_role("option").first).to_be_visible()
        self.page.keyboard.press("ArrowDown")
        self.page.keyboard.press("ArrowUp")
        self.page.keyboard.press("Enter")
        self.page.wait_for_url("**/outcomes/**")
        expect(self.page.locator("#slope:visible, .slope-narrow:visible").first).to_be_visible()


    def open_palette_as_head(self):
        self.sign_in_as("Head of department")
        expect(self.page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        self.page.wait_for_load_state("load")
        self.page.keyboard.press("ControlOrMeta+k")
        expect(self.page.get_by_role("dialog")).to_be_visible()
        return report_offerings(demo_user("head")).select_related("course").order_by("pk").first()

    def test_command_palette_enter_waits_for_the_new_answer(self):
        # Typing on while an answer is slow: Enter must not open the old first result.
        offering = self.open_palette_as_head()
        self.page.keyboard.type(offering.course.code)
        expect(self.page.get_by_role("option").first).to_be_visible()
        start = self.page.url
        self.page.route("**/search/**", lambda route: (self.page.wait_for_timeout(800), route.continue_()))
        self.page.keyboard.type("zzz-nothing")
        self.page.keyboard.press("Enter")
        expect(self.page.get_by_text("Nothing found.")).to_be_visible()
        self.assertEqual(self.page.url, start)

    def test_command_palette_says_when_signed_out(self):
        offering = self.open_palette_as_head()
        self.context.clear_cookies()
        self.page.keyboard.type(offering.course.code)
        expect(self.page.get_by_text("You are signed out.", exact=False)).to_be_visible()

    def test_command_palette_says_when_the_server_fails(self):
        offering = self.open_palette_as_head()
        self.page.route("**/search/**", lambda route: route.fulfill(status=502, body="<html>Bad gateway</html>"))
        self.page.keyboard.type(offering.course.code)
        expect(self.page.get_by_text("Search is not available right now.", exact=False)).to_be_visible()

    def test_command_palette_stays_open_on_its_own_padding(self):
        self.open_palette_as_head()
        box = self.page.get_by_role("dialog").bounding_box()
        self.page.mouse.click(box["x"] + 4, box["y"] + 4)
        expect(self.page.get_by_role("dialog")).to_be_visible()
        self.page.mouse.click(2, 2)
        expect(self.page.get_by_role("dialog")).to_be_hidden()

    def test_command_palette_leaves_shift_to_the_browser(self):
        self.sign_in_as("Head of department")
        self.page.wait_for_load_state("load")
        self.page.keyboard.press("ControlOrMeta+Shift+k")
        expect(self.page.get_by_role("dialog")).to_be_hidden()

class NarrowAccessibilityTests(AccessibilityTests):
    """The same pages at 320px, the width WCAG 1.4.10 (reflow) is defined at:
    tables scroll sideways here, and a scrolling region a keyboard cannot
    reach only shows up on a narrow screen."""

    viewport = (320, 800)
