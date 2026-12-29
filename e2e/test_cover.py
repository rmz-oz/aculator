"""An exam's own cover page: a photo on the phone, a row on the computer, an Excel file."""

import re
from io import BytesIO
from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.test import override_settings, tag
from django.urls import reverse
from openpyxl import Workbook

from grading.models import Assessment, ScanSession

from .test_a11y import AccessibilityTests, sync_playwright

if sync_playwright:
    from playwright.sync_api import expect

READ = {"name": "Defne Aksoy", "number": "2023001", "total": None, "parts": [
    {"part": "A", "max": 20, "mark": 12, "confidence": 0.99, "other": "", "box": [10, 10, 60, 40]},
    {"part": "B1", "max": 9, "mark": 7.5, "confidence": 0.5, "other": "1.5", "box": [10, 60, 60, 90]}]}


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(CLAUDE_API_KEY="test")
class CoverTests(AccessibilityTests):
    """Only its own tests: the inherited ones run in test_a11y."""

    def test_photo_becomes_a_row(self):
        self.sign_in_as("Instructor")
        final = Assessment.objects.filter(offering__instructors__username="demo_instructor").first()
        self.page.goto(self.live_server_url + reverse("scan_start", args=[final.pk]))
        self.check("scan board, waiting")
        expect(self.page.get_by_text("Waiting for the first sheet.")).to_be_visible()
        phone = self.page.context.new_page()
        phone.goto(self.live_server_url + reverse("scan_phone", args=[ScanSession.objects.get().token]))
        with patch("grading.cover.read", return_value=None):
            phone.set_input_files("#photo", settings.BASE_DIR / "grading/static/grading/campus.webp")
            expect(phone.get_by_text("It could not be read.")).to_be_visible()
        with patch("grading.cover.read", return_value=READ):
            phone.get_by_role("button", name="Try again").click()
            expect(phone.locator("#covers")).to_contain_text("In the table.")
        expect(phone.locator("#covers")).to_contain_text("B1: 7.5 or 1.5")
        board, self.page = self.page, phone
        self.check("cover phone")
        self.page = board
        expect(board.get_by_role("columnheader", name="B1 /9")).to_be_visible()
        expect(board.locator("#scan-table td.flag")).to_have_count(1)
        expect(board.locator("#scan-table td img")).to_have_count(2)
        self.check("cover board")
        board.get_by_label("2023001 B1").fill("8,5")
        board.keyboard.press("Tab")
        expect(board.locator("#scan-table td.num")).to_have_text("20.5")
        # A mark over the maximum says why it is marked, with the mouse and with the keyboard.
        board.get_by_label("2023001 B1").fill("13")
        board.keyboard.press("Tab")
        why = board.get_by_role("tooltip")
        board.locator("#scan-table td.flag").hover()
        expect(why).to_have_text("13 is more than the 9 points of B1. Look at the paper and type the right mark.")
        self.check("cover board, why a mark is marked")
        board.mouse.move(2, 2)
        board.keyboard.press("Escape")
        expect(why).to_be_hidden()
        board.get_by_label("2023001 B1").focus()
        expect(why).to_be_visible()
        # A misread number and name, then a mark of the same row.
        board.get_by_label("Student number, Defne Aksoy").fill("2023002")
        board.keyboard.press("Tab")
        board.keyboard.type("Defne Aksoylu")
        board.keyboard.press("Tab")
        board.keyboard.type("14")
        board.keyboard.press("Tab")
        board.locator("h1").click()
        expect(board.get_by_label("2023002 A")).to_have_value("14")
        expect(board.locator("#scan-latest")).to_have_text("Number: 2023002 Name: Defne Aksoylu Mark: 27 / 29")
        # B1 still has 13 of 9: the tick leads to it, then approves the row.
        tick = board.get_by_role("button", name="Approve, Defne Aksoylu")
        tick.click()
        expect(board.get_by_label("2023002 B1")).to_be_focused()
        board.keyboard.press("ControlOrMeta+a")
        board.keyboard.type("7")
        board.keyboard.press("Tab")
        tick.click()
        expect(board.locator("#scan-summary")).to_have_text("Papers read and approved: 1. The marks are ready to download.")
        expect(board.locator("#scan-table")).to_be_hidden()  # an approved paper leaves the table
        board.get_by_text("Approved papers: 1").click()
        board.get_by_role("button", name="Change, Defne Aksoylu").click()
        expect(board.locator("#scan-summary")).to_contain_text("0 approved")
        tick.click()
        expect(board.locator("#scan-approved tbody tr")).to_have_count(1)
        self.check("an approved paper")
        with board.expect_download() as download:
            board.get_by_role("link", name="Download for Excel").click()
        self.assertTrue(download.value.suggested_filename.endswith(".xlsx"))
        with board.expect_download() as download:
            board.get_by_role("button", name="Open in Google Sheets").click()
        expect(board.get_by_role("dialog")).to_contain_text(download.value.suggested_filename)
        self.check("the workbook, by hand")

    def test_scores_follow_the_file_of_the_instructor(self):
        self.sign_in_as("Instructor")
        final = Assessment.objects.filter(offering__instructors__username="demo_instructor").first()
        lo = final.offering.learning_outcomes.first().code
        final.questions = [{"name": "A", "topic": "", "max": 20, "los": {}}]
        final.save()
        session = ScanSession.objects.create(assessment=final, created_by=final.offering.instructors.first(), covers=True, question_max=[20], parts=["A"])
        session.sheets.create(student_number="2023001", name="Defne Aksoy", scores=[12], confidence=[0.99, 0.99])
        self.page.goto(self.live_server_url + reverse("scan_board", args=[session.token]))
        place = self.page.locator("#scan-levels")
        expect(place).to_contain_text("There is no LO and PO file yet")
        book = Workbook()
        book.active.append(["Question", lo])
        book.active.append(["A", 9])
        for level in (9, 4):  # a level that is not one, then the right one
            book.active["B2"] = level
            out = BytesIO()
            book.save(out)
            self.page.set_input_files("#levels-file", {"name": "mine.xlsx", "mimeType": "application/octet-stream", "buffer": out.getvalue()})
            if level == 9:
                expect(self.page.get_by_role("dialog")).to_contain_text("not a whole number from 0 to 5")
                self.page.get_by_role("button", name="Close", exact=True).click()
        expect(self.page.get_by_role("dialog")).to_contain_text("This is what mine.xlsx says")
        self.check("the levels in the file")
        self.assertEqual(Assessment.objects.get(pk=final.pk).questions[0]["los"], {})
        self.page.get_by_role("button", name="Use it").click()
        expect(place).to_contain_text("LO and PO scores follow your file, mine.xlsx.")
        self.assertEqual(Assessment.objects.get(pk=final.pk).questions[0]["los"], {lo: 4})
        # The drawing: 12 of 20 is 60, and a question leads to its LO; on a phone it fits the screen.
        question, outcome = self.page.locator('#scan-flow [data-node="0:A"]'), self.page.locator(f'#scan-flow [data-node="1:{lo}"]')
        expect(question).to_have_accessible_name("A 60%")
        expect(outcome).to_have_accessible_name(re.compile(f"^{lo} 60 "))
        question.focus()
        expect(self.page.locator("#scan-flow p")).to_have_text(f"A counts 4 of 5 in {lo}")
        self.check("the drawing of the levels")
        self.page.set_viewport_size({"width": 390, "height": 800})
        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), 390)

    @override_settings(GOOGLE_CLIENT_ID="test-client")
    def test_the_workbook_goes_to_the_own_drive(self):
        """Google itself is played here: its script hands over a token, its address answers with a link."""
        self.sign_in_as("Instructor")
        final = Assessment.objects.filter(offering__instructors__username="demo_instructor").first()
        session = ScanSession.objects.create(assessment=final, created_by=final.offering.instructors.first(), covers=True, question_max=[20], parts=["A"])
        session.sheets.create(student_number="2023001", name="Defne Aksoy", scores=[12], confidence=[0.99, 0.99])
        sent = []
        self.page.route("https://accounts.google.com/gsi/client", lambda r: r.fulfill(content_type="text/javascript", body="""
            window.google = {accounts: {oauth2: {initTokenClient: (c) => ({requestAccessToken: () => c.callback({access_token: "one-time"})})}}};"""))

        def drive(route):
            if route.request.method == "POST":
                sent.append(route.request.headers["authorization"])
            route.fulfill(json={"webViewLink": "https://docs.google.com/spreadsheets/d/1/edit"},
                          headers={"access-control-allow-origin": "*", "access-control-allow-headers": "authorization"})

        self.page.route("https://www.googleapis.com/**", drive)
        self.page.goto(self.live_server_url + reverse("scan_board", args=[session.token]))
        self.page.wait_for_function("window.google?.accounts")
        self.page.get_by_role("button", name="Open in Google Sheets").click()
        expect(self.page.get_by_role("link", name="Open the sheet")).to_have_attribute("href", "https://docs.google.com/spreadsheets/d/1/edit")
        self.assertEqual(sent, ["Bearer one-time"])


for name in [n for n in dir(AccessibilityTests) if n.startswith("test_")]:
    setattr(CoverTests, name, None)
del AccessibilityTests
