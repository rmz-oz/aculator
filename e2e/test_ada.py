"""Ada in the corner of a page, and the message she drafts (ada.js)."""

from unittest import skipUnless
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import override_settings, tag
from django.urls import reverse

from grading import agent
from grading.access import grade_entry_offerings
from grading.demo import demo_user

from .test_a11y import AccessibilityTests as Pages
from .test_flows import sync_playwright

if sync_playwright:
    from playwright.sync_api import expect

DRAFT = {"answer": "I cannot do that. The message is below.", "says": "Message", "show": "", "changes": [], "message": {"subject": "Mark sheet", "body": "It is slow."}}


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(DEMO=True, CLAUDE_API_KEY="test", SUPPORT_EMAIL="team@example.com")
class AdaTests(Pages):
    def test_she_drafts_and_the_person_sends(self):
        cache.clear()
        self.sign_in_as("Instructor")
        page, offering = self.page, grade_entry_offerings(demo_user("instructor")).order_by("-pk").first()
        page.goto(self.live_server_url + reverse("course_report", args=[offering.pk]))
        page.get_by_role("button", name="Ask Ada").click()
        panel = page.locator(".ada-panel")
        with patch.object(agent, "_claude", return_value=DRAFT):
            panel.get_by_label("Ask us").fill("It is slow")
            page.keyboard.press("Enter")
            expect(panel).to_contain_text("I cannot do that.")
        self.assertEqual(mail.outbox, [])
        self.check("a drafted message")
        panel.get_by_label("Message").fill("It is slow today.")
        panel.get_by_role("button", name="Send").click()
        expect(panel).to_contain_text("It is on its way.")
        self.assertIn("It is slow today.", mail.outbox[0].body)
        # What was said goes along to the next page, where the field is under her bubble; "No need" sends nothing.
        page.goto(self.live_server_url + reverse("course_syllabus", args=[offering.pk]))
        with patch.object(agent, "_claude", return_value=DRAFT) as claude:
            page.get_by_label("Ask us").fill("And here?")
            page.keyboard.press("Enter")
            expect(page.locator(".desk")).to_contain_text("I cannot do that.")
        self.assertIn("It is slow", claude.call_args.args[1])
        page.get_by_role("button", name="No need").click()
        expect(page.locator(".ada-mail")).to_have_count(0)
        self.assertEqual(len(mail.outbox), 1)


# Only the test above: the inherited ones run in test_a11y.
for name in dir(Pages):
    if name.startswith("test_"):
        setattr(AdaTests, name, None)
del Pages
