"""The calculator on the student's own profile (#40): a grade moves a score, the calculator types it."""

import os
from decimal import Decimal
from io import StringIO
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command
from django.test import override_settings, tag
from django.urls import reverse

from grading.models import SeenScores

from .test_flows import SHOTS, sync_playwright

if sync_playwright:
    from playwright.sync_api import expect


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(DEMO=True)
class ProfileCalculatorTests(StaticLiveServerTestCase):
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

    def test_lists_the_score_that_moved(self):
        call_command("demo_data", "--clean", students=60, stdout=StringIO())
        page = self.browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.live_server_url + reverse("login"))
        page.get_by_label("Email").fill("esin")
        page.keyboard.press("Enter")
        page.get_by_label("Password").fill("esin")
        page.keyboard.press("Enter")
        page.wait_for_url("**/profile/")
        profile = page.url
        self.assertEqual(page.locator(".calculator:not([data-solo])").count(), 0)  # nothing moved: only the one in the ring

        seen = SeenScores.objects.get()  # signing in opened the profile once
        code = min(seen.scores)
        now = Decimal(str(seen.scores[code]))
        seen.scores[code] = str(now - 8)
        seen.save()
        page.goto(profile)
        page.wait_for_function("document.querySelector('.calculator').calculator")
        page.screenshot(path=str(SHOTS / "calculator-before.png"))
        row = page.locator(".moves li")
        expect(row).to_have_count(1)
        expect(row).to_contain_text(code)
        expect(row).to_contain_text(f"{now:.1f}")
        page.screenshot(path=str(SHOTS / "calculator-after.png"))
        self.assertEqual(errors, [])

    def test_answers_questions_before_signing_in(self):
        page = self.browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.live_server_url + reverse("login"))
        says = page.locator("#says")
        for typed, answer in (("what is a program outcome", "by graduation"), ("bütünleme", "replaces the final"), ("who can see my grades", "other students cannot"),
                              ("is 70 the taget in every corse", "70"), ("12 x 7", "84"),
                              ("who is the head of computer engineering", "department page")):
            page.get_by_label("Ask us").fill(typed)
            page.get_by_label("Ask us").press("Enter")
            expect(says).to_contain_text(answer, timeout=40000)  # they think first, then say it word by word
        # Every stored question, asked as it is written, finds its own answer.
        lost = page.evaluate("""async () => {
            const bank = await (await fetch(document.getElementById("ask").dataset.bank)).json();
            return ["tr", "en"].flatMap((language) => {
                const find = answerer(bank, language);
                return bank.answers.filter((entry) => ![entry.id, "sum"].includes(find(entry[language].ask).id)).map((entry) => entry.id);
            });
        }""")
        self.assertEqual(lost, [])
        page.get_by_label("Email").fill("elif")
        page.get_by_role("button", name="Continue").click()
        expect(says).to_have_text("Hello Elif. Type your password, we are not looking.")
        self.assertEqual(errors, [])

    def test_shows_how_to_ask_until_somebody_touches(self):
        page = self.browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.live_server_url + reverse("login"))
        ask = page.get_by_label("Ask us")
        expect(page.locator("#says")).to_contain_text("by graduation", timeout=20000)
        self.assertEqual(page.locator("#answer").inner_text(), "")  # not announced: nobody asked
        expect(ask).to_have_attribute("placeholder", "Your turn, ask us", timeout=40000)
        expect(ask).not_to_have_value("", timeout=40000)  # the next one is being typed
        page.keyboard.type("es")  # the cursor was in the email field all along
        expect(ask).to_have_value("")
        expect(page.get_by_label("Email")).to_have_value("es")
        page.wait_for_timeout(1500)
        expect(ask).to_have_value("")
        self.assertEqual(errors, [])

    def test_signing_in_wrong_then_right(self):
        call_command("demo_data", "--clean", students=30, stdout=StringIO())
        page = self.browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.live_server_url + reverse("login") + "?next=" + reverse("how_it_works"))
        page.get_by_label("Email").fill("nobody")
        page.get_by_role("button", name="Continue").click()
        password = page.get_by_label("Password")
        for _ in range(3):  # each time the message is new, the field is empty and ready
            password.fill("not-the-password")
            page.get_by_role("button", name="Show what you type").click()
            expect(password).to_have_attribute("type", "text")
            page.get_by_role("button", name="Sign in").click()
            expect(password).to_have_value("")
            expect(password).to_have_attribute("type", "password")
            expect(password).to_be_focused()
            expect(page.get_by_role("alert")).to_have_text("Wrong email or password.")
        user = get_user_model().objects.create_user("somebody", password="right-password")
        page.get_by_role("button", name="Not you?").click()
        page.get_by_label("Email").fill(user.username)
        page.get_by_role("button", name="Continue").click()
        password.fill("right-password")
        password.press("Enter")
        page.wait_for_url("**" + reverse("how_it_works"))
        self.assertEqual(errors, [])

    def test_a_course_opens_with_its_tables(self):
        """transitions.js restores busy buttons on every page; it must leave everything else alone."""
        call_command("demo_data", "--clean", students=20, stdout=StringIO())
        page = self.browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(self.live_server_url + reverse("login"))
        page.get_by_label("Email").fill("doruk")
        page.keyboard.press("Enter")
        page.get_by_label("Password").fill("doruk")
        page.keyboard.press("Enter")
        page.wait_for_url(self.live_server_url + "/")
        page.get_by_role("link", name="Class report").first.click()
        expect(page.locator("table tbody tr").first).to_be_visible()
        page.get_by_text("How to read the table").first.click()
        expect(page.get_by_text("Hatched cells have no graded evidence yet", exact=False)).to_be_visible()
        self.assertEqual(errors, [])
