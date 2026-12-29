"""The head's Department page: one part at a time, an action, a reminder, an instructor and the target, each kept in place."""

from datetime import date
from io import StringIO
from unittest import skipUnless

from django.core.management import call_command
from django.test import override_settings, tag

from grading.models import Assessment, CourseOffering, DepartmentTarget, MarkReminder, POAction

from . import test_a11y
from .test_flows import sync_playwright

if sync_playwright:
    from playwright.sync_api import expect


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(DEMO=True, CLAUDE_API_KEY="")
class DepartmentTests(test_a11y.AccessibilityTests):
    # The tests of the pages run in their own class.
    for name in [name for name in dir(test_a11y.AccessibilityTests) if name.startswith("test_")]:
        locals()[name] = None
    del name

    def setUp(self):
        super().setUp()
        call_command("demo_data", students=60, stdout=StringIO())
        taught = CourseOffering.objects.filter(enrollments__isnull=False, instructors__isnull=False).distinct().order_by("-pk")[:2]
        self.late = [Assessment.objects.create(offering=o, name=f"Late {n}", max_score=10, held_on=date(2026, 12, 1)) for n, o in enumerate(taught)]
        self.late[1].offering.instructors.clear()

    def test_every_job_is_done_on_the_page(self):
        self.sign_in_as("Head of department")
        page = self.page
        expect(page.locator("#todo")).to_be_visible()
        expect(page.locator("#outcomes")).to_be_hidden()
        self.check("to do")

        job = page.locator("details.job", has_text="Late 0")
        job.locator("summary").click()
        job.get_by_role("button", name="Send").click()
        expect(page.locator(".job", has_text="Late 0")).to_contain_text("reminded today")
        self.assertEqual(MarkReminder.objects.get().assessment, self.late[0])

        job = page.locator("details.job", has_text="Late 1")
        job.locator("summary").click()
        job.locator("select").select_option(job.locator("option", has_text="Doruk").first.get_attribute("value"))
        job.get_by_role("button", name="Save").click()
        expect(page.locator("details.job", has_text="Late 1")).to_contain_text("Remind Doruk")
        self.assertEqual(self.late[1].offering.instructors.count(), 1)

        page.locator(".switch a[href='#outcomes']").click()
        expect(page.locator("#todo")).to_be_hidden()
        page.locator("#target summary").click()
        self.check("outcomes")
        page.get_by_label("Target, out of 100").fill("99")
        page.get_by_label("Why this number?").fill("A test")
        page.locator("#target").get_by_role("button", name="Save").click()
        expect(page.locator("#target")).to_contain_text("from 70 to 99")
        expect(page.locator("#po-overview-title")).to_contain_text("below 99")
        self.assertEqual(DepartmentTarget.objects.get().value, 99)

        page.locator(".switch a[href='#todo']").click()
        page.locator("#action-PO1 summary").click()
        page.locator("#action-PO1 textarea").fill("Extra lab")
        page.locator("#action-PO1").get_by_role("button", name="Save").click()
        expect(page.locator("#outcomes #action-PO1")).to_contain_text("Saved.")
        self.assertEqual(POAction.objects.get(program_outcome__code="PO1").text, "Extra lab")

        for part in ("courses", "files"):
            page.locator(f".switch a[href='#{part}']").click()
            expect(page.locator(f"#{part}")).to_be_visible()
            self.check(part)

        page.locator(".switch a[href='#courses']").click()
        page.locator(".shelf-item").last.click()
        code = page.locator(".shelf-item").last.locator("b").inner_text()
        card = page.locator("#courses .card:visible")
        expect(card).to_have_count(1)
        expect(card).to_contain_text(code)
        card.get_by_role("link", name="Class report").click()
        page.go_back()
        expect(card).to_contain_text(code)
        for item in page.locator(".shelf-item:visible").all():  # a course whose work is linked to an outcome
            item.click()
            if card.locator("[data-outcome]").count():
                break
        slice_ = card.locator("[data-outcome]").first
        slice_.focus()
        page.keyboard.press("Enter")
        expect(card.locator(".card-outcome h4")).to_contain_text(slice_.get_attribute("data-name"))
        expect(card.locator(".works")).to_be_hidden()
        self.check("an outcome of a course")
        card.get_by_role("button", name="Back to the marks").click()
        expect(card.locator(".works")).to_be_visible()
        term = page.locator(".terms button").last
        term.click()
        expect(term).to_have_attribute("aria-pressed", "true")
        expect(page.locator(f".shelf-term[data-term='{term.inner_text()}'] .card:visible")).to_have_count(1)
        self.check("an earlier term")
