"""The mark sheet in a real browser: typing, a pasted block, undo, a question taken out, the form, and the syllabus pencils."""

from datetime import date
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.test import override_settings, tag

from grading import faculty
from grading.models import CourseOffering, ScanSheet

from .test_a11y import AccessibilityTests, sync_playwright

if sync_playwright:
    from playwright.sync_api import expect

PASTE = """(text) => { const data = new DataTransfer(); data.setData("text/plain", text);
    document.activeElement.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true })); }"""


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(CLAUDE_API_KEY="test")
class MarkSheetTests(AccessibilityTests):
    """Only its own tests: the inherited ones run in test_a11y."""

    def setUp(self):
        super().setUp()
        call_command("demo_data", students=60, stdout=StringIO())
        today = patch("django.utils.timezone.localdate", return_value=date(2026, 12, 28))
        today.start()
        self.addCleanup(today.stop)
        self.offering = CourseOffering.objects.get(course__code="CSE433", term__year=2026, term__season="fall")
        self.offering.enrollments.all().delete()
        self.exam = self.offering.assessments.get(name="Midterm")
        self.exam.scan_sessions.all().delete()
        self.exam.questions = [{"name": "A", "topic": "", "max": 40, "los": {"LO1": 5}}, {"name": "B", "topic": "", "max": 60, "los": {"LO2": 4}}]
        self.exam.save()

    def test_marks_from_two_places(self):
        """Somebody else saves while the page is open: their marks come in, and the same mark is not written over."""
        session = self.exam.scan_sessions.create(created_by=self.offering.instructors.first(), question_max=[40, 60], parts=["A", "B"], covers=True)
        for name in ("One", "Two"):
            session.sheets.create(student_number=name, name=name, scores=[10, 20], confidence=[1, 1, 1], edited=[0, 1])
        self.sign_in_as("Instructor")
        page = self.page
        page.goto(f"{self.live_server_url}/offerings/{self.offering.pk}/sheet/")
        rows, saved = page.locator(".gs"), page.locator(".gsaved")
        expect(rows).to_have_count(2)
        mark = lambda row, n: rows.filter(has=page.locator(f'input[value="{row}"]')).locator(".g").nth(n)
        ScanSheet.objects.filter(name="Two").update(scores=[10, 55])
        mark("One", 2).fill("33")
        page.keyboard.press("Enter")
        expect(saved).to_have_text("Saved")
        expect(mark("Two", 3)).to_have_value("55")
        self.assertEqual(ScanSheet.objects.get(name="Two").scores, [10, 55])
        ScanSheet.objects.filter(name="Two").update(scores=[10, 44])
        mark("Two", 3).fill("12")
        page.keyboard.press("Enter")
        expect(page.locator(".bubble")).to_contain_text("changed somewhere else")
        self.assertEqual(ScanSheet.objects.get(name="Two").scores, [10, 44])

    def test_sheet(self):
        self.sign_in_as("Instructor")
        page = self.page
        page.goto(f"{self.live_server_url}/offerings/{self.offering.pk}/sheet/")
        bubble, saved, rows = page.locator(".bubble"), page.locator(".gsaved"), page.locator(".gs")
        expect(bubble).to_contain_text("Who took the exam?")
        page.locator(".gnew button").click()
        page.keyboard.type("Student 1")
        rows.first.locator(".g").nth(2).click()  # the click that ends the typing reaches the next box
        page.keyboard.type("30")
        page.keyboard.press("Tab")
        page.keyboard.type("61")
        page.keyboard.press("Enter")
        expect(bubble).to_contain_text("from 0 to 60")
        page.keyboard.type("45")
        rows.first.locator(".g").nth(3).fill("45")
        page.keyboard.press("Enter")
        expect(rows.first.locator(".gres")).to_have_text("75.0")
        expect(page.locator('[data-lo="LO1"] .gres')).to_have_text("75.0")
        expect(saved).to_have_text("Saved")
        self.assertEqual(ScanSheet.objects.get().scores, [30, 45])
        page.locator(".gnew button").click()
        page.evaluate(PASTE, "Student 2\t10\t20\nStudent 3\t12,5\t")
        expect(rows).to_have_count(3)
        expect(bubble).to_contain_text("cells are filled")
        page.keyboard.press("ControlOrMeta+z")
        expect(rows).to_have_count(2)
        page.get_by_role("button", name="Redo").click()
        expect(rows).to_have_count(3)
        page.locator(".gq th").nth(2).hover()
        page.get_by_role("button", name="Remove A", exact=True).click()
        expect(page.locator(".gp .g")).to_have_count(1)
        page.locator(".talk-next").get_by_role("button", name="Undo").click()
        expect(page.locator(".gp .g")).to_have_count(2)
        expect(rows.first.locator(".g").nth(2)).to_have_value("30")
        expect(saved).to_have_text("Saved")
        page.wait_for_timeout(600)
        page.reload()
        expect(rows).to_have_count(3)
        expect(rows.nth(2).locator(".g").nth(2)).to_have_value("12.5")
        self.check("mark sheet")
        page.get_by_role("tab", name="LO and PO").click()
        expect(page.locator(".gmatrix")).to_be_visible()
        self.check("LO and PO")

    def test_new_exam_from_an_old_one(self):
        self.sign_in_as("Instructor")
        page = self.page
        page.goto(f"{self.live_server_url}/offerings/{self.offering.pk}/sheet/")
        page.get_by_role("button", name="Add an exam").click()
        page.get_by_role("button", name="Copy from Midterm").click()
        expect(page.locator(".gp .g")).to_have_count(2)
        expect(page.locator('[data-lo="LO1"] .g').first).to_have_value("5")
        expect(page.locator(".gsaved")).to_have_text("Saved")
        page.locator(".talk-next").get_by_role("button", name="Undo").click()
        expect(page.locator(".gp .g")).to_have_count(0)
        page.get_by_role("button", name="What is next?").click()
        page.get_by_role("button", name="Copy from Midterm").click()
        page.wait_for_timeout(800)
        page.reload()
        page.get_by_role("tab", name="Exam").click()
        expect(page.locator(".gp .g")).to_have_count(2)

    def test_form_in_and_back(self):
        self.sign_in_as("Instructor")
        page = self.page
        page.goto(f"{self.live_server_url}/offerings/{self.offering.pk}/sheet/")
        data = faculty.write("CSE433", "Machine Learning", [("LO1", ""), ("LO2", "")], ["PO1"], {}, [{"name": "Midterm", "percent": 35, "questions": self.exam.questions}], [("", "Student 4", {0: [40, 30]})])
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="Upload an Excel form").click()
        chooser.value.set_files({"name": "form.xlsx", "mimeType": "application/octet-stream", "buffer": data})
        expect(page.locator(".bubble")).to_contain_text("2 questions, students with marks: 1")
        page.get_by_role("button", name="Put it in CSE 433").click()
        expect(page.locator(".gs")).to_have_count(1)
        page.get_by_role("button", name="Take it back").click()
        expect(page.locator(".gs")).to_have_count(0)

    def test_syllabus_pencils(self):
        self.sign_in_as("Instructor")
        page = self.page
        page.goto(f"{self.live_server_url}/offerings/{self.offering.pk}/syllabus/")
        page.get_by_role("button", name="Edit the books and sources").click()
        page.get_by_role("button", name="Add a book").click()
        page.keyboard.type("Another book")
        self.check("syllabus being edited")
        page.get_by_role("button", name="Save").click()
        expect(page.locator('[data-part="reading"] li').last).to_have_text("Another book")


for _name in [n for n in dir(AccessibilityTests) if n.startswith("test_")]:
    setattr(MarkSheetTests, _name, None)
del AccessibilityTests
