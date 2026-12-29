"""The demo role switcher in a real browser (#46)."""

import os
import re
from io import StringIO
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core import mail
from django.core.management import call_command
from django.test import override_settings, tag
from django.urls import reverse

from .test_flows import SHOTS, sync_playwright

if sync_playwright:
    from playwright.sync_api import expect


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(DEMO=True)
class DemoSwitcherFlowTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        super().setUpClass()
        SHOTS.mkdir(parents=True, exist_ok=True)
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        super().tearDownClass()

    def setUp(self):
        call_command("demo_data", "--clean", students=5, stdout=StringIO())
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 800})
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def test_one_click_per_role(self):
        page = self.page
        page.goto(self.live_server_url + reverse("login"))
        expect(page.get_by_role("group", name="Demo, sign in as")).to_have_count(0)  # not on the page: the name is typed
        self.shot("7-demo-sign-in")

        page.get_by_label("Email").fill("Esin")
        page.keyboard.press("Enter")
        page.get_by_label("Password").fill("Esin")
        page.keyboard.press("Enter")
        expect(page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        self.shot("8-demo-student")

        page.locator("summary[aria-label^=Account]").click()
        switcher = page.get_by_role("group", name="View as")
        expect(switcher.get_by_role("button", name="Student")).to_have_attribute("aria-current", "true")
        switcher.get_by_role("button", name="Doruk").click()
        expect(page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        expect(page.locator("main")).to_contain_text("CSE304")
        expect(page.locator("main")).not_to_contain_text("CSE101")

        page.locator("summary[aria-label^=Account]").click()
        page.get_by_role("group", name="View as").get_by_role("button", name="Head of department").click()
        page.get_by_role("link", name="Department").click()
        expect(page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        expect(page.locator("main")).to_contain_text("CSE101")
        self.shot("9-demo-head")

        page.locator("summary[aria-label^=Account]").click()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_label("Email")).to_be_visible()
        expect(page.locator("#says")).to_contain_text("Goodbye, see you soon.")
        page.reload()
        expect(page.locator("#says")).not_to_contain_text("Goodbye")

    @override_settings(EMAIL_SIGN_IN=True, SITE_URL="", DEMO_EMAIL="teacher@example.com")
    def test_an_instructor_signs_in_with_the_link_in_the_email(self):
        call_command("demo_data", "--clean", "--if-empty", students=5, stdout=StringIO())
        self.assertTrue(get_user_model().objects.filter(email="teacher@example.com").exists())
        page = self.page
        page.goto(self.live_server_url + reverse("login"))
        page.get_by_label("Email").fill("teacher@example.com")
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", level=1)).to_have_text("Look at your inbox")
        for _ in range(50):  # it leaves after the response
            if mail.outbox:
                break
            page.wait_for_timeout(100)
        link = re.search(r"http\S+/accounts/email/\S+", mail.outbox[0].body).group(0)
        page.goto(link)
        page.get_by_role("button", name="Sign in").click()
        expect(page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        self.context.clear_cookies()
        self.assertEqual(page.goto(link).status, 410)

    def test_class_report_sorts_by_a_column(self):
        """Lowest first, so the students who need help come up; a second click turns it round."""
        from django.db.models import Count

        from grading.models import CourseOffering

        offering = (
            CourseOffering.objects.filter(course__code="CSE304", instructors__username="demo_instructor")
            .annotate(students=Count("enrollments")).order_by("-students", "pk").first()
        )
        page = self.page
        page.goto(self.live_server_url + reverse("login"))
        page.get_by_label("Email").fill("doruk")
        page.keyboard.press("Enter")
        page.get_by_label("Password").fill("doruk")
        page.keyboard.press("Enter")
        expect(page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        page.goto(self.live_server_url + reverse("course_report", args=[offering.pk]))
        # The scores table; the raw scores table below it sorts on its own.
        table = page.locator("table").first
        heading = table.locator("thead th.po").first

        def column():
            index = heading.evaluate("th => th.cellIndex")
            values = table.locator("tbody tr").evaluate_all(
                f"rows => rows.map(row => row.cells[{index}].dataset.sort)"
            )
            scores = [float(v) for v in values if v is not None]
            self.assertGreaterEqual(len(scores), 2)
            self.assertEqual(values[: len(scores)], [v for v in values if v is not None], "unscored rows go last")
            return scores

        heading.get_by_role("button").click()
        expect(heading).to_have_attribute("aria-sort", "ascending")
        self.assertEqual(column(), sorted(column()))
        heading.get_by_role("button").click()
        expect(heading).to_have_attribute("aria-sort", "descending")
        self.assertEqual(column(), sorted(column(), reverse=True))

    def shot(self, name):
        self.page.screenshot(path=SHOTS / f"{name}.png", full_page=True)
