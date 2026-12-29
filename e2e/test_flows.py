"""End to end tests in a real browser (#44).

Run with `python manage.py test e2e` after `pip install -r requirements-e2e.txt`
and `playwright install chromium`. Screenshots go to E2E_SCREENSHOTS
(default: e2e-screenshots/), CI uploads them as an artifact.

Without Playwright installed these tests are skipped, so the normal test run
does not need a browser.
"""

import os
from decimal import Decimal
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import tag
from django.urls import reverse

from grading import test_scoring
from grading.access import INSTRUCTOR, STUDENT
from grading.materialized_views import refresh_materialized_views
from grading.models import Enrollment, Grade

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

SHOTS = Path(os.environ.get("E2E_SCREENSHOTS", settings.BASE_DIR / "e2e-screenshots"))
PASSWORD = "e2e-password-1"


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
class BrowserFlowTests(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        # Playwright's sync API runs an event loop in this thread; Django refuses
        # ORM calls from such a thread unless this is set.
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
        # Same numbers as the guidelines example: Elif, PO1 85.0.
        test_scoring.ElifExampleTests.setUpTestData.__func__(self)
        self.elif_.first_name, self.elif_.last_name = "Elif", "Demir"
        self.elif_.save()
        self.elif_.set_password(PASSWORD)
        self.elif_.save()
        self.elif_.groups.add(Group.objects.get_or_create(name=STUDENT)[0])
        users = get_user_model().objects
        self.head = users.create_superuser("head", password=PASSWORD)
        self.teacher = users.create_user("ayse", password=PASSWORD, first_name="Ayşe", last_name="Kaya")
        self.teacher.groups.add(Group.objects.get_or_create(name=INSTRUCTOR)[0])
        self.offering.instructors.add(self.teacher)
        self.can = users.create_user("20230002", first_name="Can", last_name="Arslan")
        Enrollment.objects.create(offering=self.offering, student=self.can)
        refresh_materialized_views()
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 800})
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def report_url(self):
        return self.live_server_url + reverse("course_report", args=[self.offering.pk])

    def log_in(self, username, next_url=""):
        self.page.goto(f"{self.live_server_url}{reverse('login')}?next={next_url}")
        self.page.get_by_label("Email").fill(username)
        self.page.keyboard.press("Enter")
        self.page.get_by_label("Password").fill(PASSWORD)
        self.page.get_by_role("button", name="Sign in").click()

    def shot(self, name):
        self.page.screenshot(path=SHOTS / f"{name}.png", full_page=True)

    def po1_cell(self):
        """Elif's cell in the PO1 column, found by the header text, not by position."""
        expect(self.page.locator("thead th", has_text="PO1").first).to_be_visible()  # the report has opened
        headers = self.page.locator("thead th").all_inner_texts()
        column = [h.strip() for h in headers].index("PO1")
        row = self.page.get_by_role("row").filter(has_text="Demir")
        return row.locator("th, td").nth(column)

    def test_head_logs_in_and_reads_the_course_report(self):
        self.log_in("head", reverse("course_report", args=[self.offering.pk]))

        expect(self.page.get_by_role("heading", level=1)).to_contain_text("CSE311")
        expect(self.po1_cell()).to_have_text("85.0")
        self.shot("1-course-report")

    def test_changed_grade_shows_up_in_the_report(self):
        grade = Grade.objects.get(enrollment=self.enrollment, assessment=self.midterm)
        self.log_in("head", reverse("admin:grading_grade_change", args=[grade.pk]))

        self.page.get_by_label("Score").fill("70")
        self.shot("2-grade-entry")
        self.page.get_by_role("button", name="Save", exact=True).click()
        expect(self.page.locator(".messagelist")).to_contain_text("was changed successfully")

        # LO1 = 0.6 * 70 + 0.4 * 80 = 74, LO2 = (0.4 * 70 + 80) / 1.4, PO1 = (2 * LO1 + LO2) / 3 = 75.048
        self.page.goto(self.report_url())
        expect(self.po1_cell()).to_have_text("75.0")
        self.assertEqual(Grade.objects.get(pk=grade.pk).score, Decimal(70))
        self.shot("3-course-report-after-change")

    def test_wrong_password_stays_on_the_sign_in_page(self):
        self.page.goto(self.live_server_url + reverse("login"))
        self.shot("0-sign-in")
        self.page.get_by_label("Email").fill("ayse")
        self.page.get_by_role("button", name="Continue").click()
        self.page.get_by_label("Password").fill("not-the-password")
        self.page.get_by_role("button", name="Sign in").click()

        expect(self.page.get_by_role("alert")).to_have_text("Wrong email or password.")

    def test_instructor_imports_grades_with_preview_and_absence(self):
        self.log_in("ayse")

        expect(self.page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        self.shot("5-instructor-home")
        self.page.get_by_role("link", name="Import grades for CSE311 Midterm").click()

        csv = SHOTS / "midterm.csv"
        csv.write_text("student_number;score\nelif;70,0\n")
        self.page.get_by_label("CSV files").set_input_files(csv)
        expect(self.page.locator("#chosen")).to_contain_text("midterm.csv")
        self.shot("6-import-chosen")
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.shot("6b-import-phone")
        self.page.set_viewport_size({"width": 1280, "height": 800})
        self.page.get_by_role("button", name="Preview", exact=True).click()

        expect(self.page.get_by_text("1 grade will be saved, 1 of them replacing an existing grade.")).to_be_visible()
        self.assertEqual(Grade.objects.get(enrollment=self.enrollment, assessment=self.midterm).score, Decimal(90))
        self.page.get_by_label("20230002 was absent").check()
        self.shot("7-import-preview")
        self.page.get_by_role("button", name="Confirm and save").click()

        expect(self.page.get_by_role("status")).to_contain_text("1 grade saved, 1 student marked absent.")
        self.shot("8-import-saved")
        self.page.get_by_role("link", name="Open the class report").click()

        # Same arithmetic as the admin flow: midterm 70 gives PO1 75.0.
        expect(self.po1_cell()).to_have_text("75.0")
        self.assertEqual(Grade.objects.get(enrollment__student=self.can, assessment=self.midterm).status, "absent")
        self.shot("9-report-after-import")

    def test_instructor_pastes_grades_and_fixes_cell_error(self):
        self.log_in("ayse", reverse("grade_import", args=[self.midterm.pk]))

        score_cells = self.page.locator('#grade-grid .tabulator-cell[tabulator-field="score"]')
        expect(score_cells).to_have_count(2)
        score_cells.nth(0).click()

        self.page.locator("#grade-grid").evaluate(
            """grid => {
                const clipboardData = new DataTransfer();
                clipboardData.setData("text/plain", "12,5\\nabc");
                grid.dispatchEvent(new ClipboardEvent("paste", {
                    clipboardData,
                    bubbles: true,
                    cancelable: true,
                }));
            }"""
        )

        expect(score_cells.nth(0)).to_have_text("12,5")
        expect(score_cells.nth(1)).to_have_text("abc")

        save_button = self.page.get_by_role("button", name="Save the marks")
        status = self.page.locator("#paste-grades-status")
        save_button.click()

        expect(score_cells.nth(1)).to_contain_text("Score must be a number.")
        expect(status).to_contain_text("Nothing was saved.")
        grades = Grade.objects.filter(assessment=self.midterm)
        self.assertFalse(grades.filter(enrollment__student=self.can).exists())
        self.assertEqual(grades.get(enrollment=self.enrollment).score, Decimal(90))

        score_cells.nth(1).dblclick()
        editor = score_cells.nth(1).locator("input")
        editor.fill("0")
        editor.press("Enter")
        save_button.click()

        expect(status).to_have_text("2 grades saved.")
        self.assertEqual(grades.get(enrollment__student=self.can).score, Decimal("12.50"))
        self.assertEqual(grades.get(enrollment=self.enrollment).score, Decimal(0))

    def test_instructor_pastes_and_edits_grades_with_the_keyboard_only(self):
        # Tab to a score cell instead of clicking it: the paste starts there,
        # and Enter opens the cell for editing (#45).
        self.log_in("ayse", reverse("grade_import", args=[self.midterm.pk]))
        score_cells = self.page.locator('#grade-grid .tabulator-cell[tabulator-field="score"]')
        expect(score_cells).to_have_count(2)

        for _ in range(40):
            self.page.keyboard.press("Tab")
            if score_cells.nth(0).evaluate("cell => cell === document.activeElement"):
                break
        else:
            self.fail("Tab never reached the first score cell")

        self.page.evaluate(
            """() => {
                const clipboardData = new DataTransfer();
                clipboardData.setData("text/plain", "55\\n66");
                document.activeElement.dispatchEvent(new ClipboardEvent("paste", {
                    clipboardData,
                    bubbles: true,
                    cancelable: true,
                }));
            }"""
        )
        expect(score_cells.nth(0)).to_have_text("55")
        expect(score_cells.nth(1)).to_have_text("66")
        expect(score_cells.nth(0)).to_be_focused()  # still where the paste started

        self.page.keyboard.press("Enter")
        editor = score_cells.nth(0).locator("input")
        expect(editor).to_be_focused()
        editor.fill("57")
        editor.press("Enter")
        self.page.get_by_role("button", name="Save the marks").click()

        expect(self.page.locator("#paste-grades-status")).to_have_text("2 grades saved.")
        grades = Grade.objects.filter(assessment=self.midterm)
        self.assertEqual(grades.get(enrollment__student=self.can).score, Decimal(57))  # first row, edited
        self.assertEqual(grades.get(enrollment=self.enrollment).score, Decimal(66))

    def test_head_sees_the_report_but_cannot_import(self):
        self.log_in("head")

        expect(self.page.locator("h1, .bubble h2", has_text="Hello").first).to_be_visible()
        expect(self.page.get_by_role("link", name="Import grades for CSE311 Midterm")).to_have_count(0)
        response = self.page.goto(self.live_server_url + reverse("grade_import", args=[self.midterm.pk]))
        self.assertEqual(response.status, 404)

    def test_student_signs_in_to_their_profile_and_not_the_report(self):
        self.log_in("elif")

        expect(self.page.get_by_role("heading", level=1)).to_have_text("Hello, Elif")
        expect(self.page.locator(".outcome").first).to_contain_text("PO1")
        expect(self.page.locator("[data-ring='ring-PO1'] svg")).to_be_visible()
        self.shot("10-student-profile")
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.shot("11-student-profile-phone")

        self.page.set_viewport_size({"width": 1280, "height": 800})
        self.page.get_by_role("link", name="PO1 85.0, how it was computed").click()
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("PO1")
        expect(self.page.locator(".sum")).to_contain_text("85.0 = Midterm 44.6 + Project 40.4")
        expect(self.page.locator("#slope svg")).to_be_visible()
        self.shot("12-po-detail")

        response = self.page.goto(self.report_url())
        self.assertEqual(response.status, 404)
        # Her own name is in the masthead; nothing from the report is on the page.
        expect(self.page.get_by_role("heading", level=1)).to_have_text("Page not found")
        expect(self.page.locator("main").get_by_text("Demir")).to_have_count(0)
        self.shot("4-student-gets-404")
