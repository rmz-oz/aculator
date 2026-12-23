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
from django.test import TestCase
from django.urls import get_resolver, reverse

from .access import HEAD, INSTRUCTOR, STUDENT
from .models import (
    Assessment,
    AssessmentLOWeight,
    Course,
    CourseOffering,
    Enrollment,
    Grade,
    LearningOutcome,
    LOPOWeight,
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
    "syllabus_import": ("get", {"teacher"}),
    "assessment_weights": ("get", {"teacher"}),
    "grade_import": ("get", {"teacher"}),
    "alms_grade_import": ("get", {"teacher"}),
    "add_makeup": ("post", {"teacher"}),
    "student_profile": ("get", {"student", "teacher", "head"}),
    "po_detail": ("get", {"student", "teacher", "head"}),
    "open_closed_term": ("post", {"teacher"}),
    "department_export": ("get", {"head"}),
    "scan_start": ("get", {"teacher"}),
    "scan_board": ("get", {"teacher"}),
    "scan_sheets": ("get", {"teacher"}),
    "scan_rows": ("get", {"teacher"}),
    "scan_export": ("get", {"teacher"}),
    "scan_edit": ("post", {"teacher"}),
    "scan_reread": ("post", {"teacher"}),
}

# The phone opens these without signing in: the token in the address is the
# key, and it ends a day after the session starts (test_scan checks both).
PHONE_LINKS = {"scan_phone", "scan_sheet_post"}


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
        cls.urls = {
            "course_report": reverse("course_report", args=[offering.pk]),
            "syllabus_import": reverse("syllabus_import", args=[offering.pk]),
            "assessment_weights": reverse("assessment_weights", args=[offering.pk]),
            "grade_import": reverse("grade_import", args=[final.pk]),
            "alms_grade_import": reverse("alms_grade_import", args=[offering.pk]),
            "add_makeup": reverse("add_makeup", args=[final.pk]),
            "student_profile": reverse("student_profile", args=[student.pk]),
            "po_detail": reverse("po_detail", args=[student.pk, "PO1"]),
            "open_closed_term": reverse("open_closed_term", args=[offering.pk]),
            "department_export": reverse("department_export", args=[term.pk, "pdf"]),
            "scan_start": reverse("scan_start", args=[final.pk]),
            **{name: reverse(name, args=[token]) for name in ("scan_board", "scan_sheets", "scan_rows", "scan_export", "scan_edit", "scan_reread")},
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
                        self.assertIn(response.status_code, {"alms_grade_import": (200, 302, 503), "scan_edit": (400,), "scan_reread": (400,)}.get(name, (200, 302)))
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
