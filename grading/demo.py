"""Demo accounts for the role switcher (#46).

Three users, a student from the fake data, an instructor and the head. They have no usable password, so
the only way in is the switcher, and the switcher exists only with DEMO=1.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db.models import Q

from . import demo_term
from .access import HEAD, INSTRUCTOR, STUDENT
from .course_syllabus import load_saved
from .models import Course, CourseFile, CourseOffering, Enrollment, ScanSession
from .plan import load_plans

# The first fake student; fake_data gives them six courses.
DEMO_STUDENT = "fake_student_0001"
DEMO_INSTRUCTOR = "demo_instructor"
DEMO_HEAD = "demo_head"

# Older demo databases had a second instructor. Their courses, papers and files go to the one there is now.
FORMER_INSTRUCTOR = "demo_instructor_2"

# The instructor taught these courses in every earlier term.
EARLIER_COURSES = ("CSE304", "CSE302", "CSE303")
# Who teaches what this term. The head teaches too, and sees every course.
TEACHERS = {
    "CSE311": (DEMO_HEAD, DEMO_INSTRUCTOR),
    "CSE321": (DEMO_HEAD, DEMO_INSTRUCTOR),
    "CSE331": (DEMO_INSTRUCTOR,),
    "CSE433": (DEMO_INSTRUCTOR,),
}
# Their calendar starts empty: uploading the syllabus is part of the demo.
WAIT_FOR_UPLOAD = ("CSE331",)

# First names for the presentation.
NAMES = {DEMO_STUDENT: "Esin", DEMO_INSTRUCTOR: "Doruk", DEMO_HEAD: "Ahmet"}

# URL slug, label, username. The order is the order on the page.
DEMO_ROLES = (
    ("student", STUDENT, DEMO_STUDENT),
    ("instructor", INSTRUCTOR, DEMO_INSTRUCTOR),
    ("head", HEAD, DEMO_HEAD),
)


def is_demo_database():
    """True when every student in the database comes from fake_data.

    DEMO=1 on a database with real students would let anyone sign in as the
    head of department with one click, so then the switcher stays shut.
    """
    User = get_user_model()
    real = User.objects.filter(groups__name=STUDENT).exclude(username__startswith="fake_student_")
    enrolled = Enrollment.objects.exclude(student__username__startswith="fake_student_")
    return not real.exists() and not enrolled.exists()


def demo_user(slug):
    """The demo account for a role slug, or None."""
    if not is_demo_database():
        return None
    for role_slug, _label, username in DEMO_ROLES:
        if role_slug == slug:
            return get_user_model().objects.filter(username=username, is_active=True).first()
    return None


def ensure_demo_accounts():
    """Create or repair the three accounts. Safe to run on every start.

    Needs the fake data: the student is a fake student and the instructor
    teaches existing offerings. Returns the usernames it could set up, none
    on a database with real students.
    """
    if not is_demo_database():
        return []
    User = get_user_model()
    # First names only on every page; older demo databases have "Demo" as a last name.
    User.objects.filter(Q(username__startswith="fake_student_") | Q(username__in=NAMES), last_name="Demo").update(last_name="")
    groups = {name: Group.objects.get_or_create(name=name)[0] for name in (STUDENT, INSTRUCTOR, HEAD)}
    ready = []

    student = User.objects.filter(username=DEMO_STUDENT).first()
    if student is not None and Enrollment.objects.filter(student=student).exists():
        student.groups.add(groups[STUDENT])
        if student.first_name != NAMES[DEMO_STUDENT]:
            student.first_name = NAMES[DEMO_STUDENT]
            student.save(update_fields=["first_name"])
        ready.append(DEMO_STUDENT)

    for username, group, email in (
        (DEMO_INSTRUCTOR, INSTRUCTOR, settings.DEMO_EMAIL),
        (DEMO_HEAD, HEAD, settings.DEMO_EMAIL),
    ):
        user, created = User.objects.get_or_create(
            username=username,
        )
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
        user.groups.add(groups[group])
        # The weak PO email of the demo goes to whoever presents it (DEMO_EMAIL), never to a real address in git.
        if (user.first_name, user.email) != (NAMES[username], email):
            user.first_name, user.email = NAMES[username], email
            user.save(update_fields=["first_name", "email"])
        ready.append(username)

    instructor = User.objects.get(username=DEMO_INSTRUCTOR)
    instructor.teaching.add(*CourseOffering.objects.filter(course__code__in=EARLIER_COURSES))
    former = User.objects.filter(username=FORMER_INSTRUCTOR, is_active=True).first()
    if former is not None:
        instructor.teaching.add(*former.teaching.all())
        former.teaching.clear()
        ScanSession.objects.filter(created_by=former).update(created_by=instructor)
        CourseFile.objects.filter(uploaded_by=former).update(uploaded_by=instructor)
        former.is_active = False
        former.save(update_fields=["is_active"])

    return ready


def ensure_demo_plans():
    """This term's classes and weekly plans, with the demo people in them. Returns the courses that got a plan."""
    if not is_demo_database():
        return []
    # CSE 301 is Computer Architecture in the catalogue; older demo databases gave its code to a made-up course.
    if not Course.objects.filter(code="CSE304").exists():
        Course.objects.filter(code="CSE301", name="Software Engineering").update(code="CSE304")
    people = {u.username: u for u in get_user_model().objects.filter(username__in=NAMES)}
    student = people.get(DEMO_STUDENT)
    if student is not None:
        demo_term.load(student)
    load_saved()
    added = load_plans({}, [student] if student else [], WAIT_FOR_UPLOAD)
    instructor = people.get(DEMO_INSTRUCTOR)
    if instructor is not None:  # this term only the courses above; the earlier terms keep the old ones
        instructor.teaching.remove(*instructor.teaching.filter(term__year=2026, term__season="fall").exclude(files__uploaded_by=instructor).exclude(course__code__in=TEACHERS))
    for offering in CourseOffering.objects.filter(term__year=2026, term__season="fall", course__code__in=TEACHERS):
        teachers = [people[name] for name in TEACHERS[offering.course.code] if name in people]
        if teachers:
            offering.instructors.remove(*[u for u in people.values() if u not in teachers])
            offering.instructors.add(*teachers)
    return added
