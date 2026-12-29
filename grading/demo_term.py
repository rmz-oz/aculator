"""This term's classes of the demo: Exploratory Data Analysis, Machine Learning and Esin's other courses.

Learning outcomes are those of the university's course catalogue. The shares of the course grade are those
of the syllabuses (CSE 311, 321, 331, 412) and of the catalogue (CSE 433). CSE 331's syllabus maps every
outcome to PO5 at level 4; the other LO-PO levels are proposals, the catalogue has none. The students are
the fake ones and every mark is made up.
"""

import random
from datetime import date
from decimal import Decimal
from zlib import crc32

from django.contrib.auth import get_user_model
from django.db import transaction

from .materialized_views import refresh_scores
from .models import (
    Assessment,
    AssessmentLOWeight,
    Course,
    CourseOffering,
    Enrollment,
    Grade,
    GradeChange,
    LearningOutcome,
    LOPOWeight,
    POComponent,
    Term,
)

# Parts of the CSE 433 midterm of 14 December 2026, from its cover. Points and topics are the paper's own.
ML_MIDTERM = [
    {"name": "A", "topic": "True or false", "max": 20, "los": {"LO1": 4, "LO3": 2, "LO4": 2}},
    {"name": "B1", "topic": "The end-to-end project with an SVM", "max": 9, "los": {"LO1": 2, "LO2": 5}},
    {"name": "B2", "topic": "Tuning and choosing: SVM, tree, random forest", "max": 9, "los": {"LO3": 5, "LO4": 3}},
    {"name": "B3", "topic": "Error functions", "max": 9, "los": {"LO1": 2, "LO4": 5}},
    {"name": "B4", "topic": "Classification", "max": 9, "los": {"LO1": 4, "LO4": 3}},
    {"name": "B5", "topic": "Regression", "max": 9, "los": {"LO1": 4, "LO4": 3}},
    {"name": "C", "topic": "Check it", "max": 15, "los": {"LO2": 3, "LO4": 3}},
    {"name": "D", "topic": "Case study: length of hospital stay", "max": 20, "los": {"LO2": 4, "LO3": 4, "LO4": 3}},
]

# code: name, ECTS, class size next to Esin, [(LO text, {PO: level})],
# [(assessment, % of the grade, day, {LO: 0 to 5} or its parts, Esin's mark or None when not graded yet)]
# No course serves PO11: that is one of the demo's scenarios (demo_scenarios.UNMEASURED_PO).
CLASSES = {
    "CSE311": ("Software", 6, 32, [
        ("Work in an agile team: SCRUM, user stories, project management and team communication.", {6: 4, 7: 3, 10: 4}),
        ("Learn and do web development with Django and the MVC architecture.", {3: 4, 4: 3}),
        ("Use GitHub, continuous integration and test driven development with Python's unittest.", {4: 5}),
    ], [
        ("Midterm I", 25, date(2026, 11, 10), {1: 5, 2: 2, 3: 3}, 92),
        ("Midterm II", 25, date(2026, 12, 22), {1: 2, 2: 4, 3: 5}, 88),
        ("Attendance", 10, None, {1: 3}, None),
        ("Project", 40, date(2026, 12, 29), {1: 5, 2: 5, 3: 5}, None),
    ]),
    "CSE321": ("Data Systems", 6, 30, [
        ("Create a conceptual database design with the entity-relationship model.", {3: 4}),
        ("Translate a conceptual design into the relational model.", {2: 3, 3: 3}),
        ("Apply normal forms to remove redundancy.", {2: 4}),
        ("Write SQL queries to query and modify data.", {4: 4}),
        ("Design software tools that use databases to manage their data.", {3: 4, 4: 3}),
    ], [
        ("Midterm I", 25, date(2026, 11, 26), {1: 4, 2: 4, 3: 4, 4: 5}, 90),
        ("Midterm II", 25, date(2026, 12, 24), {3: 3, 4: 4, 5: 4}, None),
        ("Attendance", 10, None, {5: 2}, None),
        ("Project", 40, date(2026, 12, 29), {1: 5, 2: 4, 3: 3, 4: 4, 5: 5}, None),
    ]),
    "CSE331": ("Exploratory Data Analysis", 6, 36, [
        ("Learn the concepts in data exploration, prediction and inference.", {5: 4}),
        ("Learn and use data visualization techniques.", {5: 4}),
        ("Learn exploratory techniques for summarizing data.", {5: 4}),
        ("Use Python packages for data exploration, statistical analysis and data visualization.", {5: 4}),
    ], [
        ("Midterm 1", Decimal("22.5"), date(2026, 11, 18), {1: 5, 2: 4, 3: 4}, 94),
        ("Midterm 2", Decimal("22.5"), date(2026, 12, 11), {1: 5, 2: 2, 3: 4}, 91),
        ("Assignment 1", Decimal("6.25"), date(2026, 10, 27), {1: 3, 3: 4, 4: 5}, 96),
        ("Assignment 2", Decimal("6.25"), date(2026, 11, 24), {2: 5, 3: 5, 4: 4}, 92),
        ("Assignment 3", Decimal("6.25"), date(2026, 12, 8), {1: 4, 2: 3, 4: 5}, 95),
        ("Assignment 4", Decimal("6.25"), date(2026, 12, 29), {1: 4, 2: 4, 3: 3, 4: 5}, None),
        ("Final", 30, None, {1: 5, 2: 4, 3: 4, 4: 2}, None),
    ]),
    "CSE412": ("AI in Healthcare", 7, 0, [
        ("Understand the fundamentals of AI and its applications in healthcare.", {1: 4}),
        ("Evaluate the potential of AI in the key areas of healthcare.", {1: 2, 2: 3}),
        ("Apply AI tools and models to healthcare data.", {4: 4, 5: 3}),
        ("Analyse the ethical, legal and regulatory concerns of AI in healthcare.", {9: 5}),
        ("Assess the effect of AI on healthcare systems, policy and society.", {9: 3}),
    ], [
        ("Midterm I", 15, date(2026, 11, 13), {1: 5, 2: 4, 4: 3}, 89),
        ("Midterm II", 15, date(2026, 12, 18), {2: 3, 4: 5, 5: 4}, 93),
        ("Final project", 30, date(2026, 12, 25), {3: 5, 4: 2, 5: 2}, None),
        ("Final exam", 40, None, {1: 5, 2: 4, 3: 3, 4: 4, 5: 4}, None),
    ]),
    "CSE433": ("Machine Learning", 7, 0, [  # no class yet: its papers are read with the phone in the demo
        ("Understand fundamental machine learning algorithms and their parameters", {1: 4}),
        ("Implement a machine learning pipeline", {3: 3, 4: 4}),
        ("Select the right algorithm for the right job", {2: 4}),
        ("Understand how to measure and improve a machine learning algorithm's performance", {2: 3, 5: 5}),
    ], [
        ("Midterm", 35, date(2026, 12, 14), ML_MIDTERM, None),
        ("Assignment 1", 4, date(2026, 10, 19), {1: 2, 2: 5}, None),
        ("Assignment 2", 4, date(2026, 11, 2), {2: 5, 4: 3}, None),
        ("Assignment 3", 4, date(2026, 11, 16), {1: 4, 3: 3}, None),
        ("Assignment 4", 4, date(2026, 11, 30), {3: 5, 4: 4}, None),
        ("Assignment 5", 4, date(2027, 1, 4), {2: 4, 3: 4, 4: 4}, None),
        ("Final", 45, None, {1: 5, 2: 4, 3: 5, 4: 5}, None),
    ]),
}
GRADED = {"CSE311": ("Midterm I", "Midterm II"), "CSE321": ("Midterm I",),
          "CSE331": ("Midterm 1", "Midterm 2", "Assignment 1", "Assignment 2", "Assignment 3")}
FIRST = {"CSE331": 5, "CSE311": 100, "CSE321": 140}  # where the class starts in the list of fake students
WEAKEST = {("CSE304", "Midterm"): 71, ("CSE304", "Final"): 76}  # Esin does well, but not at everything


def _levels(work):
    """{LO number: level} of an assessment; for one with parts, each part counts by its points."""
    if isinstance(work, dict):
        return work
    total = sum(part["max"] for part in work)
    levels = {}
    for part in work:
        for lo, level in part["los"].items():
            levels[int(lo[2:])] = levels.get(int(lo[2:]), 0) + level * part["max"] / total
    return levels


def _outcomes_and_work(offering, los, work):
    components = {}
    for component in POComponent.objects.select_related("program_outcome"):
        components.setdefault(component.program_outcome.code, []).append(component)
    outcomes = {}
    for number, (text, levels) in enumerate(los, 1):
        lo, _new = LearningOutcome.objects.get_or_create(offering=offering, code=f"LO{number}", defaults={"description": text})
        outcomes[number] = lo
        for po, level in levels.items():
            for component in components.get(f"PO{po}", ()):
                LOPOWeight.objects.get_or_create(learning_outcome=lo, component=component, defaults={"weight": level})
    made = {}
    shares = {}
    for name, percent, day, what, _mark in work:
        made[name], _new = Assessment.objects.update_or_create(offering=offering, name=name, defaults={
            "percent": percent, "held_on": day, "questions": what if isinstance(what, list) else [],
        })
        for number, level in _levels(what).items():
            shares.setdefault(number, {})[name] = float(percent) * level
    for number, parts in shares.items():
        whole = sum(parts.values())
        for name, share in parts.items():
            AssessmentLOWeight.objects.get_or_create(assessment=made[name], learning_outcome=outcomes[number], defaults={
                "weight": Decimal(share / whole).quantize(Decimal("0.0001"))})
    return made


def applied():
    return LearningOutcome.objects.filter(offering__course__code="CSE433", offering__term__year=2026, offering__term__season="fall").exists()


@transaction.atomic
def load(esin):
    """The classes of 2026 Fall, once. Returns the course codes it filled."""
    if applied() or not POComponent.objects.exists():
        return []
    before = GradeChange.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
    term, _new = Term.objects.get_or_create(year=2026, season=Term.Season.FALL)
    fakes = list(get_user_model().objects.filter(username__startswith="fake_student_").exclude(pk=esin.pk).order_by("username")[:200])
    dice, touched = random.Random(331), set()
    for code, (name, ects, size, los, work) in CLASSES.items():
        course, _new = Course.objects.get_or_create(code=code, defaults={"name": name, "ects": ects})
        offering, _new = CourseOffering.objects.get_or_create(course=course, term=term)
        touched.add(offering.pk)
        made = _outcomes_and_work(offering, los, work)
        if code != "CSE433":
            seat, _new = Enrollment.objects.get_or_create(offering=offering, student=esin)
            for title, _percent, _day, _what, mark in work:
                if mark is not None:
                    Grade.objects.get_or_create(enrollment=seat, assessment=made[title], defaults={"score": mark})
        people = fakes[FIRST[code]:FIRST[code] + size] if size else []
        seats = Enrollment.objects.bulk_create([Enrollment(offering=offering, student=student) for student in people])
        grades = []
        for seat in seats:
            able = dice.gauss(71, 10)
            grades += [Grade(enrollment=seat, assessment=made[title], term=term, score=round(max(18, min(99, dice.gauss(able, 8)))))
                       for title in GRADED[code]]
        Grade.objects.bulk_create(grades)
    touched |= _good_marks(esin)
    GradeChange.objects.filter(pk__gt=before).delete()  # loading is not a grade change
    students = [esin.pk]
    transaction.on_commit(lambda: refresh_scores(touched, students))
    return list(CLASSES)


def _good_marks(esin):
    """Esin is a good student: 84 to 96 in the courses of the fake data, except where WEAKEST says."""
    grades = list(Grade.objects.filter(enrollment__student=esin, status=Grade.Status.GRADED)
                  .exclude(enrollment__offering__course__code__in=CLASSES).select_related("assessment", "enrollment__offering__course"))
    for grade in grades:
        code, name = grade.enrollment.offering.course.code, grade.assessment.name
        mark = WEAKEST.get((code, name), 84 + crc32(f"{code}{name}".encode()) % 13)
        grade.score = grade.assessment.max_score * mark / 100
    Grade.objects.bulk_update(grades, ["score"])
    return {grade.enrollment.offering_id for grade in grades}
