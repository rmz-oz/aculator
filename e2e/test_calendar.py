"""The calendar page in a real browser: hover, a syllabus, a wish, a drag, and deleting."""

import base64
from datetime import date
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.test import override_settings, tag

from grading import agent
from grading.bologna import CatalogueError
from grading.models import CourseFile, PlanItem, ScanSheet

from .test_a11y import AccessibilityTests, sync_playwright
from .test_cover import READ

if sync_playwright:
    from playwright.sync_api import expect

FOUND = [{"kind": kind, "week": None, "date": day, "given": "", "title": title, "title_tr": ""} for kind, day, title in (
    ("lecture", "2026-12-15", "Prediction"), ("exam", "2026-12-22", "Midterm 2"), ("homework", "2027-01-05", "Assignment 4: Regression"))]

from grading.test_course_setup import NEW

DROP = """([photo, steps]) => { const data = new DataTransfer();
            data.items.add(new File([Uint8Array.from(atob(photo), (c) => c.charCodeAt(0))], "cover.webp", { type: "image/webp" }));
            for (const step of steps) document.body.dispatchEvent(new DragEvent(step, { bubbles: true, cancelable: true, dataTransfer: data })); }"""


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(CLAUDE_API_KEY="test")
class CalendarTests(AccessibilityTests):
    """Only its own tests: the inherited ones run in test_a11y."""

    def setUp(self):
        super().setUp()
        call_command("demo_data", students=60, stdout=StringIO())
        today = patch("django.utils.timezone.localdate", return_value=date(2026, 12, 28))
        today.start()
        self.addCleanup(today.stop)

    def test_instructor(self):
        self.sign_in_as("Instructor")
        page, bubble, buttons = self.page, self.page.locator(".bubble"), self.page.locator(".talk-next")
        expect(page.get_by_role("heading", level=1)).to_have_text("December")
        expect(page.locator(".wk.now")).to_have_text("15")
        expect(bubble).to_contain_text("Hello Doruk, I am Ada")
        expect(bubble).to_contain_text("We are in week 15")
        self.check("calendar, instructor")

        course = page.locator(".course-list section", has_text="CSE 331")
        page.locator(".shelf-item", has_text="CSE 331").click()
        course.get_by_role("button", name="Upload a file").click()
        with patch.object(agent, "read_syllabus", return_value=FOUND), page.expect_file_chooser() as chooser:
            buttons.get_by_role("button", name="Syllabus").click()
            chooser.value.set_files({"name": "plan.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4"})
            expect(bubble).to_contain_text("We found 3 days in CSE 331")
        bubble.get_by_role("checkbox").first.uncheck()
        self.check("days found")
        buttons.get_by_role("button", name="Put 2 days on the calendar").click()
        expect(bubble).to_contain_text("2 days are on the calendar")

        page.get_by_role("button", name="Previous").click()  # it had turned to the next day found
        exam = page.locator('[data-day="2026-12-22"]')
        expect(exam).to_contain_text("331 exam")
        exam.hover()
        expect(page.get_by_role("tooltip")).to_contain_text("Midterm 2")
        exam.locator(".e", has_text="331").drag_to(page.locator('[data-day="2026-12-23"]'))
        buttons.get_by_role("button", name="Move it").click()
        expect(page.locator('[data-day="2026-12-23"]')).to_contain_text("331 exam")
        self.check("a day")

        item = PlanItem.objects.get(title__startswith="Assignment 4", offering__course__code="CSE331")
        raw = {"do": "move", "id": str(item.pk), "course": "", "kind": "", "title": "", "title_tr": "", "date": "2026-12-29", "page": ""}
        with patch.object(agent, "_claude", return_value={"answer": "Press the <b>button</b>.", "says": "29 Dec", "show": "2026-12-29", "changes": [raw]}):
            page.get_by_placeholder("Ask Ada, or say what to do").fill("Move assignment 4 to tomorrow")
            page.keyboard.press("Enter")
            expect(bubble).to_contain_text("Press the <b>button</b>.")
        buttons.get_by_role("button", name="Move: CSE 331").click()
        expect(page.locator('[data-day="2026-12-29"]')).to_contain_text("331 Assignment 4")

        course.get_by_role("button", name="Delete: plan.pdf").click()
        expect(bubble).to_contain_text("Its 2 days leave the calendar too.")
        buttons.get_by_role("button", name="Yes, delete").click()
        expect(bubble).to_contain_text("Deleted")
        self.assertFalse(CourseFile.objects.exists())
        expect(page.locator('[data-day="2026-12-23"]')).not_to_contain_text("331")

        with patch.object(agent, "_claude", return_value=None):
            page.get_by_role("button", name="What should I do this week?").click()
            expect(bubble).to_contain_text("We cannot answer that right now.")
        course.locator("summary").click()
        expect(course.get_by_role("link", name="Esin", exact=True)).to_be_visible()
        self.check("the class")

    def test_a_dropped_photo_of_a_cover(self):
        self.sign_in_as("Instructor")
        page, bubble = self.page, self.page.locator(".bubble")
        photo = base64.b64encode((settings.BASE_DIR / "grading/static/grading/campus.webp").read_bytes()).decode()
        page.evaluate(DROP, [photo, ["dragenter"]])
        expect(page.locator(".drop-veil.on")).to_contain_text("Drop the photo")
        self.check("a picture over the page")
        with patch("grading.course_setup.recognise", return_value={"kind": "exam_paper", "code": "", "title": ""}):
            page.evaluate(DROP, [photo, ["drop"]])
            expect(page.locator(".drop-veil.on")).to_have_count(0)
            expect(bubble).to_contain_text("What is this?")
        self.check("a dropped picture")
        with patch("grading.cover.read", return_value=READ):
            page.get_by_role("button", name="Exam covers, CSE 433 Midterm").click()
            expect(bubble).to_contain_text("1 read, CSE 433 Midterm", timeout=20000)
        self.check("a cover read")
        page.get_by_role("link", name="Open the table").click()
        expect(page.locator("#scan-table")).to_be_visible()
        self.assertEqual(ScanSheet.objects.count(), 1)

    def choose(self, name, data=b"%PDF-1.4"):
        with self.page.expect_file_chooser() as chooser:
            self.page.locator("[data-choose]").click()
        chooser.value.set_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})

    def test_ada_knows_the_file_sets_up_a_course_and_adds_the_class(self):
        self.sign_in_as("Instructor")
        page, bubble = self.page, self.page.locator(".bubble")
        self.choose("CSE331_Assignment04.pdf")
        expect(bubble).to_contain_text("This is homework of CSE 331")
        page.mouse.move(0, 0)  # the course under the pointer lights its days
        self.check("a known file")
        page.get_by_role("button", name="It is something else").click()
        expect(bubble).to_contain_text("What is this?")
        self.choose("CSE331_Assignment04.pdf")
        page.get_by_role("button", name="Put it in CSE 331").click()
        expect(bubble).to_contain_text("The file is saved")
        self.choose("CSE455_Syllabus.pdf")
        with patch("grading.agent._claude", return_value=NEW), patch("grading.bologna.fetch_details", side_effect=CatalogueError("no")):
            page.get_by_role("button", name="Set up CSE 455").click()
            expect(bubble).to_contain_text("2 learning outcomes from the syllabus")
        self.check("a course to set up")
        page.get_by_role("button", name="Set up CSE 455").click()
        expect(bubble).to_contain_text("CSE 455 is ready")
        with page.expect_file_chooser() as chooser:
            page.locator(".talk-next").get_by_role("button", name="Add students from a list").click()
        chooser.value.set_files({"name": "list.csv", "mimeType": "text/csv", "buffer": b"Student number,Name\nfake_student_0002,Student2\nfake_student_0003,Student3\n"})
        page.get_by_role("button", name="Add 2 students to CSE 455").click()
        expect(bubble).to_contain_text("2 students are in CSE 455 now")
        page.locator(".course-list section", has_text="CSE 455").get_by_role("link", name="Syllabus", exact=True).click()
        expect(page.get_by_role("heading", level=1)).to_have_text("CSE 455 Deep Learning")
        expect(page.locator(".syllabus-grading")).to_contain_text("40%")
        self.check("a syllabus")

    def test_head_sees_every_course_and_changes_their_own(self):
        page = self.page
        self.sign_in_as("Head of department")
        page.get_by_role("link", name="Calendar").click()
        expect(page.locator(".course-list section")).to_have_count(2)
        expect(page.locator(".bubble")).to_contain_text("Hello Ahmet")
        self.check("head's calendar")
        other = page.locator(".day .e.exam", has_text="412").first
        expect(other).not_to_have_attribute("draggable", "true")
        other.click()
        expect(page.locator(".day-list")).to_contain_text("CSE 412")
        expect(page.locator("[data-remove]")).to_have_count(0)
        page.get_by_role("button", name="My courses").click()
        expect(page.locator(".day .e", has_text="412")).to_have_count(0)
        page.reload()
        expect(page.locator(".day .e", has_text="311").first).to_be_visible()
        expect(page.locator(".day .e", has_text="412")).to_have_count(0)
        page.get_by_role("button", name="All courses").click()
        expect(page.locator(".day .e.exam", has_text="412").first).to_be_visible()

    def test_student_and_head_drop_a_file(self):
        photo = base64.b64encode((settings.BASE_DIR / "grading/static/grading/campus.webp").read_bytes()).decode()
        page, answer = self.page, {"text": "First idea.\nFirst step.", "says": "Trees"}
        for role, choice, other in (("Student", "Explain this question", "Which topic is this?"), ("Head of department", "Which outcomes does it support?", "Summarize it")):
            self.sign_in_as(role)
            bubble, buttons = page.locator(".bubble"), page.locator(".talk-next")
            expect(bubble).to_contain_text("Hello")
            self.check(f"{role}, assistant")
            page.evaluate(DROP, [photo, ["dragenter", "drop"]])
            expect(bubble).to_contain_text("What shall we do with it?")
            self.check(f"{role}, a dropped file")
            with patch.object(agent, "look", return_value=answer) as look:
                buttons.get_by_role("button", name=choice).click()
                expect(bubble).to_contain_text("First step.")
                page.get_by_label("Ask us").fill("And then?")
                page.get_by_label("Ask us").press("Enter")
                expect(bubble).to_contain_text("And then?")
                expect(buttons.get_by_role("button", name=other)).to_be_visible()
                self.assertEqual(look.call_count, 2)
                self.assertEqual((look.call_args.args[1], look.call_args.args[4]), ("And then?", "image/jpeg"))
            with page.expect_file_chooser() as chooser:
                page.get_by_role("button", name="Drag a photo or PDF here").click()
            chooser.value.set_files({"name": "a.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4"})
            expect(bubble).to_contain_text("a.pdf")
            page.context.clear_cookies()

    def test_student_with_the_keyboard(self):
        self.sign_in_as("Student")
        page = self.page
        expect(page.locator(".course-list section")).to_have_count(10)
        expect(page.locator(".bubble")).to_contain_text("Hello Esin, I am Ada")
        idea = page.locator(".idea")
        expect(idea).to_be_visible(timeout=40000)
        self.check("calendar, student, with an idea")
        idea.get_by_role("button", name="No, thank you").click()
        expect(idea).to_be_hidden()
        page.locator('[data-day="2026-12-28"]').focus()
        page.keyboard.press("ArrowRight")
        expect(page.get_by_role("tooltip")).to_contain_text("CSE 311")
        page.keyboard.press("Enter")
        expect(page.locator(".bubble")).to_contain_text("tomorrow")
        expect(page.locator(".bubble").get_by_role("button")).to_have_count(0)
        page.keyboard.press("ArrowDown")
        expect(page.get_by_role("heading", level=1)).to_have_text("January")
        page.get_by_role("link", name="My outcomes").click()
        expect(page.locator(".skills-ring")).to_be_visible()


for name in [n for n in dir(AccessibilityTests) if n.startswith("test_")]:
    setattr(CalendarTests, name, None)
del AccessibilityTests
