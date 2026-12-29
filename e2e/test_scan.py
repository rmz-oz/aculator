"""Reading a pile of cover sheets from one photo, watched on the projector (decision 0015).

The photo is made here: the printed labels, with digits typed into the boxes,
six to a page as they come out of the printer.
"""

import base64
import os
import re
from io import StringIO
from unittest import skipUnless

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command
from django.db.models import Count
from django.test import override_settings, tag
from django.urls import reverse

from grading.models import Assessment, Grade, ScanSheet

from .test_flows import SHOTS, sync_playwright

if sync_playwright:
    from playwright.sync_api import expect

QUESTIONS = [20, 30, 50]
WRITE = """(points) => {
  document.querySelector('.toolbar').remove();
  document.querySelectorAll('.label-strip').forEach((label, i) => {
    const boxes = [...label.querySelectorAll('.box')];
    const total = points[i].reduce((a, b) => a + b, 0);
    const text = points[i].map((p) => String(p).padStart(2, ' ')).join('') + String(total).padStart(3, ' ');
    boxes.forEach((box, k) => { box.style.cssText += ';font:7.4mm Helvetica,Arial;text-align:center;line-height:9mm'; box.textContent = text[k].trim(); });
  });
}"""


@tag("e2e")
@skipUnless(sync_playwright, "playwright is not installed")
@override_settings(DEMO=True)
class ScanStageTests(StaticLiveServerTestCase):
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

    def test_one_photo_fills_the_stage_and_the_import(self):
        call_command("demo_data", "--clean", students=60, stdout=StringIO())
        final = (
            Assessment.objects.filter(name="Final", offering__instructors__username="demo_instructor", offering__term__season="fall")
            .annotate(students=Count("offering__enrollments")).order_by("-offering__term__year", "-students").first()
        )
        Grade.objects.filter(assessment=final).delete()
        number = final.offering.enrollments.count()
        self.assertGreaterEqual(number, 4)
        points = [[8 + i, 21 + i, 40 - 3 * i] for i in range(min(6, number))]

        desk = self.browser.new_context(viewport={"width": 1280, "height": 720}).new_page()
        errors = []
        desk.on("pageerror", lambda e: errors.append(str(e)))
        desk.goto(self.live_server_url + reverse("login"))
        desk.get_by_label("Email").fill("doruk")
        desk.keyboard.press("Enter")
        desk.get_by_label("Password").fill("doruk")
        desk.keyboard.press("Enter")
        desk.wait_for_url(self.live_server_url + "/")
        desk.goto(self.live_server_url + reverse("scan_start", args=[final.pk]))
        desk.fill("#questions", ", ".join(map(str, QUESTIONS)))
        desk.get_by_role("button", name="Start reading").click()
        board = desk.url
        token = board.rstrip("/").split("/")[-1]

        desk.goto(self.live_server_url + reverse("scan_sheets", args=[token]) + "?strips=1&first=6")
        desk.evaluate(WRITE, points)
        photo = base64.b64encode(desk.locator(".page").first.screenshot(scale="css")).decode()

        desk.goto(self.live_server_url + reverse("scan_stage", args=[token]))
        expect(desk.get_by_text("Point a phone here")).to_be_visible()
        phone = self.browser.new_context(viewport={"width": 390, "height": 844}).new_page()
        phone.on("pageerror", lambda e: errors.append(str(e)))
        phone.goto(self.live_server_url + reverse("scan_phone", args=[token]))
        read = phone.evaluate(
            """async (data) => { const image = new Image(); image.src = 'data:image/png;base64,' + data;
               await image.decode(); return scanImage(image); }""", photo)
        self.assertEqual(len(read["sheets"]), len(points))

        expect(desk.locator("#count")).to_have_text(str(len(points)), timeout=20000)
        expect(desk.locator("#dots circle")).to_have_count(len(points))
        expect(desk.locator("#who")).to_have_text("")  # no names on a projector until asked
        desk.keyboard.press("n")
        expect(desk.locator("#who")).not_to_have_text("")
        desk.wait_for_timeout(1200)
        desk.screenshot(path=str(SHOTS / "scan-stage.png"))

        stored = [s.scores for s in ScanSheet.objects.order_by("student_number")]
        self.assertEqual(stored, points)
        # One paper whose written total does not add up. It is set here: how a machine
        # draws the digits decides which one the reader would doubt.
        second = ScanSheet.objects.order_by("student_number")[1]
        self.assertEqual(second.written_total, sum(points[1]))
        ScanSheet.objects.filter(pk=second.pk).update(written_total=sum(points[1]) + 10)

        desk.goto(board)
        expect(desk.locator("#scan-table tbody tr")).to_have_count(len(points))
        last = desk.evaluate("document.querySelector('#scan-table .num').textContent")
        desk.wait_for_function("(sum) => document.getElementById('scan-calculator').calculator?.now.text === sum", arg=last)
        desk.screenshot(path=str(SHOTS / "scan-board-calculator.png"))
        wrong = desk.locator("#scan-table tbody tr", has_text=second.student_number)
        expect(wrong.locator("td.flag").last).to_have_attribute("data-why", re.compile("^The paper says"))
        desk.get_by_role("button", name="Send the sums to the import preview").click()
        expect(desk.get_by_text(f"{len(points)} grades will be saved")).to_be_visible()
        self.assertEqual(Grade.objects.filter(assessment=final).count(), 0)
        desk.get_by_role("button", name="Confirm and save").click()
        expect(desk.get_by_role("status")).to_contain_text(f"{len(points)} grades saved")
        self.assertEqual(Grade.objects.filter(assessment=final).count(), len(points))
        self.assertEqual(errors, [])
