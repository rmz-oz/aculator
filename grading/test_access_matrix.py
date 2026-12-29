"""Every page with an id in its address, opened by every role (audit, December 4).

Changing the id in the address is the easy way to read what is not yours. The
table below says who may open each page; anyone else gets 404, so the page
does not even confirm the id exists, and a visitor who is not signed in goes
to the login page. A new address with an id fails the last test until it is
added here.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from django.urls import get_resolver, reverse
from django.utils import timezone

from .access import HEAD, INSTRUCTOR, STUDENT
from .models import (
    Assessment,
    AssessmentLOWeight,
    Course,
    CourseFile,
    CourseOffering,
    Enrollment,
    Grade,
    HeadRequest,
    LearningOutcome,
    LOPOWeight,
    PlanItem,
    POComponent,
    ProgramOutcome,
    ScanSession,
    Term,
)

ROLES = ("anonymous", "student", "other_student", "teacher", "other_teacher", "head")

# Page name -> (method, the roles that may open it). The address always
# points at the teacher's offering, its assessment or its student.
ALLOWED = {
    "course_report": ("get", {"teacher", "head"}),
    "class_outcomes": ("get", {"teacher", "head"}),
    "syllabus_import": ("get", {"teacher"}),
    "assessment_weights": ("get", {"teacher"}),
    "grade_import": ("get", {"teacher"}),
    "alms_grade_import": ("get", {"teacher"}),
    "add_makeup": ("post", {"teacher"}),
    "student_profile": ("get", {"student", "teacher", "head"}),
    "po_detail": ("get", {"student", "teacher", "head"}),
    "open_closed_term": ("post", {"teacher"}),
    "department_export": ("get", {"head"}),
    "mark_remind": ("post", {"head"}),
    "instructor_add": ("post", {"head"}),
    "request_done": ("post", {"teacher"}),
    "gradebook": ("get", {"teacher", "head"}),
    "calendar_item": ("post", {"teacher"}),
    "file_upload": ("post", {"teacher"}),
    "course_syllabus": ("get", {"student", "teacher", "head"}),
    "class_add": ("post", {"teacher"}),
    "file_read": ("post", {"teacher"}),
    "file_days": ("post", {"teacher"}),
    "course_file": ("get", {"student", "teacher", "head"}),
    "file_edit": ("post", {"teacher"}),
    "file_delete": ("post", {"teacher"}),
    "scan_start": ("get", {"teacher"}),
    "scan_connect": ("post", {"teacher"}),
    "scan_board": ("get", {"teacher"}),
    "scan_sheets": ("get", {"teacher"}),
    "scan_stage": ("get", {"teacher"}),
    "scan_stage_data": ("get", {"teacher"}),
    "scan_rows": ("get", {"teacher"}),
    "scan_export": ("get", {"teacher"}),
    "scan_edit": ("post", {"teacher"}),
    "scan_approve": ("post", {"teacher"}),
    "scan_reread": ("post", {"teacher"}),
    "scan_who": ("post", {"teacher"}),
    "exam_workbook": ("get", {"teacher"}),
    "exam_levels": ("post", {"teacher"}),
    "exam_levels_form": ("get", {"teacher"}),
    "mark_sheet": ("get", {"teacher", "head"}),
    "mark_sheet_save": ("post", {"teacher"}),
    "mark_sheet_upload": ("post", {"teacher"}),
    "mark_form": ("get", {"teacher", "head"}),
    "syllabus_save": ("post", {"teacher"}),
}

# The phone opens these without signing in: the token in the address is the
# key, and it ends a day after the session starts (test_scan and test_cover check both).
# The sign-in link in an email is a key too (test_email_signin).
PHONE_LINKS = {"scan_phone", "scan_cover_read", "scan_sheet_post", "email_enter"}


@override_settings(CLAUDE_API_KEY="test")
class AccessMatrixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        groups = {name: Group.objects.get_or_create(name=name)[0] for name in (STUDENT, INSTRUCTOR, HEAD)}
        term = Term.objects.create(year=2026, season=Term.Season.FALL)
        po = ProgramOutcome.objects.create(code="PO1")
        component = POComponent.objects.create(program_outcome=po, code="a")
        cls.people = {}
        offerings = {}
        for side in ("", "other_"):
            teacher = users.create_user(f"{side}teacher")
            teacher.groups.add(groups[INSTRUCTOR])
            student = users.create_user(f"{side}student")
            student.groups.add(groups[STUDENT])
            course = Course.objects.create(code=f"C{len(offerings)}", name="Course", ects=5)
            offering = CourseOffering.objects.create(course=course, term=term)
            offering.instructors.add(teacher)
            lo = LearningOutcome.objects.create(offering=offering, code="LO1")
            LOPOWeight.objects.create(learning_outcome=lo, component=component, weight=1)
            final = Assessment.objects.create(offering=offering, name="Final", max_score=Decimal(100))
            AssessmentLOWeight.objects.create(assessment=final, learning_outcome=lo, weight=Decimal(1))
            enrollment = Enrollment.objects.create(offering=offering, student=student)
            Grade.objects.create(enrollment=enrollment, assessment=final, score=Decimal(80))
            cls.people[f"{side}teacher"], cls.people[f"{side}student"] = teacher, student
            offerings[side] = (offering, final, student)
        head = users.create_user("head")
        head.groups.add(groups[HEAD])
        cls.people["head"] = head
        offering, final, student = offerings[""]
        token = ScanSession.objects.create(assessment=final, created_by=cls.people["teacher"], question_max=[50, 50]).token
        day = PlanItem.objects.create(offering=offering, kind="homework", title="A", date="2026-12-29")
        file = CourseFile.objects.create(offering=offering, kind="syllabus", name="a.pdf", content_type="application/pdf", size=5, data=b"%PDF-")
        cls.urls = {
            "course_report": reverse("course_report", args=[offering.pk]),
            "class_outcomes": reverse("class_outcomes", args=[offering.pk]),
            "syllabus_import": reverse("syllabus_import", args=[offering.pk]),
            "assessment_weights": reverse("assessment_weights", args=[offering.pk]),
            "grade_import": reverse("grade_import", args=[final.pk]),
            "alms_grade_import": reverse("alms_grade_import", args=[offering.pk]),
            "add_makeup": reverse("add_makeup", args=[final.pk]),
            "student_profile": reverse("student_profile", args=[student.pk]),
            "po_detail": reverse("po_detail", args=[student.pk, "PO1"]),
            "open_closed_term": reverse("open_closed_term", args=[offering.pk]),
            "department_export": reverse("department_export", args=[term.pk, "pdf"]),
            "mark_remind": reverse("mark_remind", args=[final.pk]),
            "instructor_add": reverse("instructor_add", args=[final.offering_id]),
            "request_done": reverse("request_done", args=[HeadRequest.objects.create(to=cls.people["teacher"], text="a", sent_at=timezone.now()).pk]),
            "gradebook": reverse("gradebook", args=[offering.pk]),
            "calendar_item": reverse("calendar_item", args=[day.pk]),
            "course_syllabus": reverse("course_syllabus", args=[offering.pk]),
            "class_add": reverse("class_add", args=[offering.pk]),
            "file_upload": reverse("file_upload", args=[offering.pk]),
            **{name: reverse(name, args=[file.pk]) for name in ("file_read", "file_days", "course_file", "file_delete", "file_edit")},
            **{name: reverse(name, args=[offering.pk]) for name in ("mark_sheet", "mark_sheet_save", "mark_sheet_upload", "mark_form", "syllabus_save")},
            "scan_start": reverse("scan_start", args=[final.pk]),
            "scan_connect": reverse("scan_connect", args=[final.pk]),
            **{name: reverse(name, args=[token]) for name in ("scan_board", "scan_sheets", "scan_stage", "scan_stage_data", "scan_rows", "scan_export", "scan_edit", "scan_approve", "scan_reread", "scan_who")},
            **{name: reverse(name, args=[final.pk]) for name in ("exam_workbook", "exam_levels", "exam_levels_form")},
        }

    def test_each_role_opens_only_its_own(self):
        for name, (method, allowed) in ALLOWED.items():
            for role in ROLES:
                with self.subTest(page=name, role=role):
                    self.client.logout()
                    if role != "anonymous":
                        self.client.force_login(self.people[role])
                    response = getattr(self.client, method)(self.urls[name])
                    if role == "anonymous":
                        self.assertEqual(response.status_code, 302)
                        self.assertIn(reverse("login"), response["Location"])
                    elif role in allowed:
                        # 503: ALMS is not set up in the tests, and the page says so.
                        self.assertIn(response.status_code, {"alms_grade_import": (200, 302, 503), "mark_sheet_save": (400,), "mark_sheet_upload": (400,), "syllabus_save": (400,), "scan_edit": (400,), "scan_approve": (400,), "scan_reread": (400,), "scan_who": (400, 404), "exam_levels": (400,), "calendar_item": (400,), "instructor_add": (400,), "class_add": (400,), "file_upload": (400,), "file_read": (503,)}.get(name, (200, 302)))
                        if response.status_code == 302:
                            self.assertNotIn(reverse("login"), response["Location"])
                    else:
                        self.assertEqual(response.status_code, 404)

    def test_every_address_with_an_id_is_in_the_table(self):
        with_ids = {
            pattern.name for pattern in get_resolver().url_patterns
            if getattr(pattern, "name", None) and "<" in str(pattern.pattern) and pattern.name != "demo_switch"
        }
        self.assertEqual(with_ids, set(ALLOWED) | PHONE_LINKS)
