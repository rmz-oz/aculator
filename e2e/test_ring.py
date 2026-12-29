"""The ring of skills on the student's and the instructor's first page, in a real browser."""

import re
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.test import override_settings, tag

from .test_a11y import AccessibilityTests, sync_playwright

if sync_playwright:
    from playwright.sync_api import expect


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
class RingTests(AccessibilityTests):
    """Only its own tests: the inherited ones run in test_a11y."""

    def open(self, role):
        call_command("demo_data", "--clean", students=60, stdout=StringIO())
        self.sign_in_as(role)
        self.bubble = self.page.locator(".skills .bubble")
        expect(self.bubble).to_contain_text("strongest")

    def test_story_what_if_and_suggested_questions(self):
        for role in ("Student", "Instructor"):
            with self.subTest(role=role):
                self.page.context.clear_cookies()
                self.open(role)
                self.check(f"ring, {role}")
                for words in ("Strongest", "Weakest", "What pulls it down", "What would have been enough"):
                    self.page.get_by_role("button", name="Next").click()
                    expect(self.bubble).to_contain_text(words)
                self.page.get_by_role("button", name="What if?").click()
                number, slider = self.bubble.locator(".number"), self.page.locator(".skills-move input").first
                slider.fill("0")
                before = float(number.inner_text())
                slider.fill("100")
                self.assertGreater(float(number.inner_text()), before)
                self.check(f"moving a grade, {role}")
                self.page.get_by_role("button", name="Back to the real scores").click()
                self.page.get_by_role("button", name="How many are below the target?").click()
                expect(self.bubble).to_contain_text(re.compile("are below 70|Every measured skill is on target"))

    def test_a_skill_opens_with_the_keyboard(self):
        self.open("Student")
        slice_ = self.page.locator(".skills-ring g[data-po]:not(.none)").first
        name = slice_.locator(".name").text_content()
        slice_.focus()
        self.page.keyboard.press("Enter")
        expect(self.bubble.get_by_role("heading")).to_have_text(name)

    @override_settings(CLAUDE_API_KEY="test")
    def test_typed_question_is_answered_with_and_without_claude(self):
        self.open("Student")
        field = self.page.get_by_placeholder("Ask Ada in your own words")
        with patch("grading.assistant.answer", return_value={"text": "Study <b>data</b> first.", "outcomes": ["PO1"]}):
            field.fill("What should I study?")
            field.press("Enter")
            expect(self.bubble).to_have_text("Study <b>data</b> first.")
            expect(self.page.locator(".skills-ring g.lit")).to_have_count(1)
            self.check("an answer")
        with patch("grading.assistant.answer", return_value=None):
            field.fill("Which skill is the weakest?")
            field.press("Enter")
            expect(self.bubble).to_contain_text("Weakest")
            field.fill("Will it rain?")
            field.press("Enter")
            expect(self.bubble).to_contain_text("only calculators")


for name in [n for n in dir(AccessibilityTests) if n.startswith("test_")]:
    setattr(RingTests, name, None)
del AccessibilityTests
