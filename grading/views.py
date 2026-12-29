import hashlib
import json
import random
import re
import time
from collections import Counter
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core import signing
from django.db import OperationalError, transaction
from django.db.models import Case, Count, Exists, IntegerField, OuterRef, Prefetch, Value, When
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import Resolver404, resolve, reverse
from django.utils import timezone
from django.utils.formats import number_format
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.module_loading import import_string
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from . import assistant, bologna, email_signin, palette, plan
from .access import (
    HEAD,
    INSTRUCTOR,
    STUDENT,
    can_view_student,
    grade_entry_offerings,
    report_offerings,
    role_of,
    visible_enrollments,
)
from .accreditation import accreditation_pdf
from .alms import ALMSError
from .alms_import import assessment_snapshot, build_preview
from .board import board
from .bologna import CatalogueError
from .course_cards import add_cards
from .course_syllabus import department_syllabuses
from .demo import demo_user
from .department import term_matrix, write_action
from .department_export import term_matrix_pdf, term_matrix_xlsx
from .department_page import department_page
from .electives import elective_suggestions
from .explain import explain_all, explain_po
from .figures import class_spread
from .grade_checks import check_scores
from .grade_history import grade_change_actor
from .grade_import import (
    grades_fingerprint,
    is_serialization_failure,
    parse_grade_files,
    serializable_transaction,
    validate_pasted_grades,
    validate_score,
)
from .how_it_works import elif_example
from .late_marks import remind
from .models import (
    Assessment,
    AssessmentLOWeight,
    CourseFile,
    CourseOffering,
    Enrollment,
    Grade,
    HeadRequest,
    LearningOutcome,
    LOPOWeight,
    ProgramOutcome,
    Term,
)
from .ring import class_note, class_ring, outcome_names, student_ring
from .ring import words as ring_words
from .score_changes import after_response, seen_since_last_visit
from .services import (
    DEPARTMENT_MIN_STUDENTS,
    MIN_ASSESSMENTS_FOR_SCORE,
    attempt_order,
    counting_enrollment_ids,
    department_po_scores,
    display,
    po_report,
    report_scores_from_views,
    student_component_scores,
    student_po_scores,
    weighted_mean,
)
from .target import po_target
from .term_line import term_line

ONE = Decimal(1)


def _score_cell(score, evidence_count, target=None):
    if score is None or evidence_count == 0:
        return {"state": "empty"}
    if evidence_count < MIN_ASSESSMENTS_FOR_SCORE:
        return {"state": "low_evidence", "count": evidence_count}
    value = display(score)
    return {"state": "score", "value": value, "sort": value, "below": target is not None and value < target}


def _natural(text):
    """Student2 before Student10: numbers inside a name sort by value."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold()) for part in re.split(r"(\d+)", text)]


def _po_sort_key(code):
    digits = "".join(ch for ch in code if ch.isdigit())
    return int(digits) if digits else 0


def _share_at_or_above(values, target):
    """Percentage of `values` at or above `target`, or None with no scores (#20)."""
    if not values:
        return None
    # Compare the shown value, so the share agrees with the red cells.
    return display(Decimal(100 * sum(display(v) >= target for v in values)) / len(values), "1")


class SignIn(LoginView):
    """The sign-in page."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["nav"] = "signin"  # nothing to navigate to yet
        # The season in newyear.js: its picture is there before the characters are.
        today = timezone.localdate()
        context["winter"] = (today.month, today.day) >= (12, 15) or (today.month, today.day) <= (1, 7)
        return context


def email_link(request):
    """Ask for a sign-in link by email (email_signin.py). The answer is the same for every address."""
    if not settings.EMAIL_SIGN_IN:
        raise Http404
    form = email_signin.EmailLinkForm(request.POST or None)
    sent = request.method == "POST" and form.is_valid()
    if sent:
        address = form.cleaned_data["email"]
        if email_signin.allowed(address):
            after_response(email_signin.send_link, address, request.build_absolute_uri("/"))
    return render(request, "registration/email_link.html", {"form": form, "sent": sent, "minutes": email_signin.MINUTES})


@never_cache
def email_enter(request, token):
    """The link in the email. Opening it signs nobody in, because mail scanners open links too; the button does."""
    if not settings.EMAIL_SIGN_IN:
        raise Http404
    user = email_signin.user_of(token)
    if user is not None and request.method == "POST":
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("home")
    response = render(request, "registration/email_enter.html", {"person": user}, status=200 if user else 410)
    # Not to other sites. "no-referrer" would also empty the Origin header, and the button would fail the CSRF check.
    response["Referrer-Policy"] = "same-origin"
    return response


def how_it_works(request):
    """The Elif example as a scrolling walkthrough (#56). Open without signing in:
    it opens the final demo."""
    return render(request, "grading/how_it_works.html", {
        "nav": "how",
        "example": elif_example(po_target()),
        "target": po_target(),
    })


@login_required
def home(request):
    """Start page: the month calendar (board.py) for whoever has courses this term.

    ?view=skills, and everybody else, gets the page before it. Students go to their own profile; instructors and the head
    get the offerings they may open, newest term first, with the assessments
    an instructor can import grades for."""
    role = role_of(request.user)
    if request.GET.get("view") != "skills" and (days := board(request.user)):
        return render(request, "grading/calendar.html", {
            "nav": "calendar", "board": days, "claude": assistant.enabled(), "file_kinds": CourseFile.Kind.choices,
            "syllabuses": department_syllabuses() if role == HEAD else (),
        })
    if role == STUDENT:
        return redirect("student_profile", student_id=request.user.pk)

    writable = set(grade_entry_offerings(request.user).values_list("pk", flat=True))
    assessments = Assessment.objects.annotate(graded=Count("grades")).order_by("name")
    offerings = (
        report_offerings(request.user)
        .select_related("course", "term")
        .annotate(students=Count("enrollments", distinct=True))
        .prefetch_related("instructors", Prefetch("assessments", queryset=assessments))
        .annotate(season_order=Case(
            When(term__season=Term.Season.FALL, then=Value(3)),
            When(term__season=Term.Season.SUMMER, then=Value(2)),
            default=Value(1),
            output_field=IntegerField(),
        ))
        .order_by("-term__year", "-season_order", "course__code")
    )
    # One group per term, newest first. The newest is open; earlier terms fold
    # away so an instructor with years of courses does not scroll past them all.
    terms = []
    for o in offerings:
        if not terms or terms[-1]["term"] != o.term:
            terms.append({"term": o.term, "courses": []})
        terms[-1]["courses"].append({"offering": o, "can_import": o.pk in writable})
    add_cards(terms)
    # An instructor without a course this term has no calendar; what the head asks for stands here then.
    context = {"nav": "home", "terms": terms, "po_target": po_target(), "asks": HeadRequest.objects.filter(to=request.user, done_at=None).select_related("sent_by")}
    if role == INSTRUCTOR:
        ring = class_ring(request.user)
        context.update(_ring_context(ring, request.user))
        if not ring:
            context["note"] = class_note(request.user)
    if role == HEAD:
        return render(request, "grading/department.html", {**context, **department_page(request, terms)})
    return render(request, "grading/home.html", context)


@login_required
@require_POST
def po_action(request):
    """The head writes, changes or clears the planned action for a PO below target."""
    if role_of(request.user) != HEAD:
        raise Http404
    pk = request.POST.get("program_outcome", "")
    if not pk.isdigit():
        raise Http404
    po = get_object_or_404(ProgramOutcome, pk=pk)
    text = request.POST.get("text", "").strip()[:2000]
    write_action(request.user, po, text)
    return redirect(f"{reverse('home')}?view=skills&saved={po.code}#action-{po.code}")


@login_required
def accreditation(request):
    """The head downloads the accreditation file: results, evidence and actions of every outcome."""
    if role_of(request.user) != HEAD:
        raise Http404
    content = accreditation_pdf()
    if content is None:
        raise Http404
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = 'inline; filename="aculator-accreditation.pdf"'
    return response


@login_required
@require_POST
def mark_remind(request, assessment_id):
    """The head asks the instructors of a piece of work for its marks; they see it on their first page (board.py)."""
    if role_of(request.user) != HEAD:
        raise Http404
    remind(get_object_or_404(Assessment, pk=assessment_id), request.user)
    return redirect(f"{reverse('home')}?view=skills#late-marks")


@login_required
def department_export(request, term_id, fmt):
    """The head downloads one term's PO results as PDF or Excel (#36)."""
    if role_of(request.user) != HEAD or fmt not in ("pdf", "xlsx"):
        raise Http404
    term = get_object_or_404(Term, pk=term_id)
    matrix = term_matrix(term)
    if fmt == "pdf":
        content, content_type = term_matrix_pdf(matrix), "application/pdf"
    else:
        content = term_matrix_xlsx(matrix)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    # The stored season, not its translation: a header takes ASCII names only.
    filename = f"po-{term.year}-{term.season}.{fmt}".lower()
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
def course_report(request, offering_id):
    """Instructor view of one offering: per-student and class LO/PO scores.

    Only the head of department and the offering's instructors may open it
    (grading.access.report_offerings); everyone else gets 404, so the page does
    not even confirm that the offering exists. A logged out visitor is sent to
    the login page instead (#77).
    """
    offering = get_object_or_404(
        report_offerings(request.user).select_related("course", "term"),
        pk=offering_id,
    )
    los = list(offering.learning_outcomes.all())
    # A course can set its own bar for "share at or above" (#20); the
    # department default otherwise, same as the rest of the app.
    target = (
        Decimal(offering.course.threshold) if offering.course.threshold is not None
        else Decimal(po_target())
    )
    enrollments = sorted(
        offering.enrollments.select_related("student"),
        key=lambda e: (_natural(e.student.last_name), _natural(e.student.first_name), _natural(e.student.username)),
    )

    # Read precomputed LO/PO scores from materialized views.
    scores = report_scores_from_views(enrollments)

    lo_values = {lo.pk: [] for lo in los}
    po_values = {}
    rows = []
    for enrollment in enrollments:
        lo_scores, po_scores, lo_counts, po_counts = scores[enrollment.pk]
        # The class average uses only the scores the table shows as numbers;
        # a single assessment is too thin to pull the average around.
        for lo in los:
            score = lo_scores.get(lo.pk)
            if score is not None and lo_counts.get(lo.pk, 0) >= MIN_ASSESSMENTS_FOR_SCORE:
                lo_values[lo.pk].append(score)
        for code, score in po_scores.items():
            values = po_values.setdefault(code, [])
            if po_counts.get(code, 0) >= MIN_ASSESSMENTS_FOR_SCORE:
                values.append(score)
        rows.append({
            "student": enrollment.student,
            "lo_cells": [_score_cell(lo_scores.get(lo.pk), lo_counts.get(lo.pk, 0), target) for lo in los],
            "po_scores": po_scores,
            "po_counts": po_counts,
        })

    po_codes = sorted(po_values, key=_po_sort_key)
    for row in rows:
        row["po_cells"] = [
            _score_cell(row["po_scores"].get(code), row["po_counts"].get(code, 0), target) for code in po_codes
        ]

    lo_class_avg = [
        display(weighted_mean([(v, ONE) for v in lo_values[lo.pk]]))
        for lo in los
    ]
    po_class_avg = [
        display(weighted_mean([(v, ONE) for v in po_values[code]]))
        for code in po_codes
    ]
    # Average and threshold side by side (#20): the average can hide a
    # struggling minority that a share of students clearing the bar shows.
    lo_class_share = [_share_at_or_above(lo_values[lo.pk], target) for lo in los]
    po_class_share = [_share_at_or_above(po_values[code], target) for code in po_codes]

    raw_assessments, raw_avg = _raw_percentages(offering, enrollments, rows)
    names = outcome_names()
    spread = class_spread(los, po_codes, rows, target, names)

    can_import = grade_entry_offerings(request.user).filter(pk=offering.pk).exists()
    # Only an instructor of the course gets the import and makeup buttons.
    assessments = list(offering.assessments.annotate(
        has_makeup=Exists(Assessment.objects.filter(replaces=OuterRef("pk"))),
    ).order_by("name")) if can_import else []
    return render(request, "grading/course_report.html", {
        "offering": offering,
        "los": los,
        "po_codes": po_codes,
        "rows": rows,
        "lo_class_avg": lo_class_avg,
        "po_class_avg": po_class_avg,
        "lo_class_share": lo_class_share,
        "spread": spread,
        "po_class_share": po_class_share,
        "raw_assessments": raw_assessments,
        "raw_avg": raw_avg,
        "line": term_line(raw_assessments, raw_avg, rows, timezone.localdate()) if can_import else None,
        "target": display(target, "1"),
        "po_heads": [(code, names.get(code, "")) for code in po_codes],
        "can_import": can_import,
        "alms_import": can_import and bool(getattr(settings, "ALMS_GRADEBOOK_LOADER", None)),
        "assessments": assessments,
        # A makeup replaces the final (regulation art. 32/9): offered for a final without one.
        "makeup_for": [
            a for a in assessments if a.replaces_id is None and not a.has_makeup and "final" in a.name.casefold()
        ],
        "nav": "home",
    })


def _raw_percentages(offering, enrollments, rows):
    """Each student's score on each assessment as a percentage of its max, before any weights.

    Adds row["raw_cells"] to each row of the report and returns the assessments
    with the class average of each. Absent counts as 0, as it does in the
    scores (#72). A final that the student's graded makeup replaces is shown
    but marked, and left out of the average (decision 0011).
    """
    assessments = list(offering.assessments.order_by("pk"))
    grades = {
        (g.enrollment_id, g.assessment_id): g
        # The term names the partition (#33).
        for g in Grade.objects.filter(term_id=offering.term_id, assessment__offering=offering).only(
            "enrollment_id", "assessment_id", "score", "status",
        )
    }
    makeups = [a for a in assessments if a.replaces_id]
    values = {a.pk: [] for a in assessments}
    for enrollment, row in zip(enrollments, rows):
        replaced = {
            m.replaces_id for m in makeups
            if (g := grades.get((enrollment.pk, m.pk))) and g.status == Grade.Status.GRADED
        }
        cells = []
        for a in assessments:
            grade = grades.get((enrollment.pk, a.pk))
            if grade is None:
                cells.append({"state": "missing"})
                continue
            percent = grade.score / a.max_score * 100
            if a.pk not in replaced:
                values[a.pk].append(percent)
            cells.append({
                "state": "absent" if grade.status == Grade.Status.ABSENT else "score",
                "value": display(percent),
                "sort": percent,
                "replaced": a.pk in replaced,
            })
        row["raw_cells"] = cells
    averages = [display(sum(v) / len(v)) if v else None for v in values.values()]
    return assessments, averages


# How long the profile keeps saying what moved, through reloads (#52).
SCORE_NOTICE_SECONDS = 3600


def _score_notice(request, student, rows):
    """What moved since the student last saw their profile, kept in the session for an hour.

    Only a page the student asked for counts as seeing it: a HEAD request or a
    browser prefetch does not use the notice up, and a reload shows it again.
    """
    prefetch = request.headers.get("Sec-Purpose", request.headers.get("Purpose", "")).startswith("prefetch")
    if request.method != "GET" or prefetch:
        return []
    found = seen_since_last_visit(student, {row["code"]: row["own"] for row in rows if not row["thin"]})
    now = int(time.time())
    if found:
        request.session["score_notice"] = {
            "at": now,
            "moved": [
                {"code": c["code"], "old": str(c["old"]), "new": str(c["new"]), "size": str(c["size"]), "up": c["delta"] > 0}
                for c in found
            ],
        }
    notice = request.session.get("score_notice")
    if not notice or now - notice["at"] > SCORE_NOTICE_SECONDS:
        request.session.pop("score_notice", None)
        return []
    return notice["moved"]


def _calculator_for(moved, met):
    """What the calculator types on the profile (#40): the best news among the changes.

    A PO now met comes before one that only rose, and that before one that
    fell. It hops for a PO that is met, never for a score that went down.
    """
    if not moved:
        return ""
    best = max(moved, key=lambda c: (c["up"] and met.get(c["code"], False), c["up"], Decimal(c["size"])))
    good = met.get(best["code"], False)
    return json.dumps({
        "label": best["code"], "from": number_format(Decimal(best["old"]), 1), "text": number_format(Decimal(best["new"]), 1),
        "from_tone": "low" if Decimal(best["old"]) < Decimal(po_target()) else "good",
        "tone": "good" if good else "low", "hop": best["up"] and good,
        "act": "" if good else "hug",
        "gain": ("+" if best["up"] else "−") + number_format(Decimal(best["size"]), 1),
    })


@login_required
def student_profile(request, student_id):
    """A student's cross-course PO scores next to the anonymous department average (#14).

    Open to the student themselves, their instructors and the head
    (grading.access.can_view_student); everyone else gets 404. An instructor
    sees the scores from the courses they teach only, not the student's other
    courses (grading.access.visible_enrollments).
    """
    student, own_profile, enrollments = _profile_scope(request, student_id)
    from_report = _from_report(request, student)
    components = student_component_scores(student, enrollments)
    own = student_po_scores(student, enrollments)
    report = po_report(components, po_target())
    target = Decimal(po_target())
    department = department_po_scores()
    po_codes = sorted(set(own) | set(department), key=_po_sort_key)

    explanations = explain_all(student, enrollments)
    names_of = outcome_names()
    rows = []
    for code in po_codes:
        shown = display(own.get(code))
        mean = display(department.get(code))
        parts = report.get(code, {}).get("components", {})
        # "PO1.a below 70" only when PO1 has more parts than a; alone it is PO1.
        names = {c: code if len(parts) == 1 else f"{code}.{c}" for c in parts}
        below = sorted(names[c] for c, item in parts.items() if item["status"] == "not met")
        missing = sorted(names[c] for c, item in parts.items() if item["status"] == "no evidence")
        explanation = explanations.get(code)
        evidence = len(explanation.grades) if explanation else 0
        thin = shown is not None and evidence < MIN_ASSESSMENTS_FOR_SCORE
        rows.append({
            "code": code,
            "name": names_of.get(code, ""),
            "own": shown,
            "department": mean,
            # Red means below the PO target: a component under it. Below the
            # department mean is only a comparison and stays black. Compare
            # what is shown: 85.0 must not read as below 85.0.
            # One assessment is too thin to judge against the target or the mean (#42).
            "thin": thin,
            "evidence": evidence,
            "below_target": bool(below) and not thin,
            "below_average": not thin and shown is not None and mean is not None and shown < mean,
            "components_below": below,
            "components_missing": missing if shown is not None else [],
            "ring": _ring(explanation) if explanation and not thin else None,
        })

    # Only the student's own visit counts as seeing their scores (#52), and
    # only scores shown as numbers: a thin one reads "1 grade".
    moved = _score_notice(request, student, rows) if own_profile else []
    moved = [{**change, "name": names_of.get(change["code"], "")} for change in moved]
    met = {row["code"]: not row["below_target"] and not row["components_missing"] for row in rows}

    return render(request, "grading/student_profile.html", {
        "student": student,
        "rows": rows,
        "moved": moved,
        "calculator": _calculator_for(moved, met),
        "retakes": _retakes(student, enrollments),
        "elective_suggestions": elective_suggestions(student, rows)
        if own_profile or role_of(request.user) == HEAD else [],
        "target": display(target, "1"),
        "own_profile": own_profile,
        "all_courses": own_profile or role_of(request.user) == HEAD,
        "min_students": DEPARTMENT_MIN_STUDENTS,
        "from_report": from_report,
        "nav": "home" if own_profile else None,
        **_ring_context(student_ring(student, explanations, department, own) if own_profile else None, request.user),
    })


def _ring_context(ring, user):
    return {"ring": ring, "ring_words": ring_words(ring["who"], user.first_name or user.username), "claude": assistant.enabled()} if ring else {}


@login_required
@require_POST
def ask(request):
    """A typed question about the viewer's own ring and calendar. {} when the page should answer by itself."""
    question = request.POST.get("question", "").strip()[:200]
    role = role_of(request.user)
    if not question or role is None:
        raise Http404
    if not assistant.enabled():
        return JsonResponse({})
    ring = student_ring(request.user) if role == STUDENT else class_ring(request.user)
    calendar = plan.facts(request.user)
    return JsonResponse((assistant.answer(question, ring, request.user, calendar) if ring or calendar else None) or {})


def _retakes(student, enrollments):
    """Courses the student took more than once, each attempt the viewer may see,
    and whether it counts across courses (#104). Empty for most students."""
    every = Enrollment.objects.filter(student=student)
    repeated = (
        every.values("offering__course_id").annotate(n=Count("id")).filter(n__gt=1)
        .values_list("offering__course_id", flat=True)
    )
    if not repeated:
        return []
    visible = (enrollments if enrollments is not None else Enrollment.objects.all()).filter(
        student=student, offering__course_id__in=list(repeated),
    ).select_related("offering__course", "offering__term")
    counting = counting_enrollment_ids(student)
    counted_order = {
        e.offering.course_id: attempt_order(e.offering)
        for e in every.filter(pk__in=counting).select_related("offering__term")
    }
    courses = {}
    for enrollment in sorted(visible, key=lambda e: attempt_order(e.offering)):
        if enrollment.pk in counting:
            status = "counts"
        elif not enrollment.grades.exists():
            status = "no grades"
        elif attempt_order(enrollment.offering) < counted_order.get(enrollment.offering.course_id, (0,)):
            status = "replaced"
        else:
            status = "no grades"
        courses.setdefault(enrollment.offering.course, []).append({"enrollment": enrollment, "status": status})
    return [{"course": course, "attempts": attempts} for course, attempts in courses.items()]


def _from_report(request, student):
    """The class report a profile was opened from (?from=<offering>), if the
    viewer may open that report and the student is in it; otherwise None, so a
    hand-edited link shows nothing extra."""
    try:
        offering_id = int(request.GET.get("from", ""))
    except ValueError:  # also "²", which str.isdigit() lets through
        return None
    return (
        report_offerings(request.user)
        .select_related("course", "term")
        .filter(pk=offering_id, enrollments__student=student)
        .first()
    )


def _profile_scope(request, student_id):
    """The student, whether it is the viewer's own profile, and the enrollments to count.

    The student reads all their own courses, even if they also teach one; an
    instructor only the courses they teach (grading.access.visible_enrollments).
    """
    student = get_object_or_404(get_user_model(), pk=student_id)
    if not can_view_student(request.user, student):
        raise Http404
    own_profile = student.pk == request.user.pk
    return student, own_profile, None if own_profile else visible_enrollments(request.user)


def _ring(explanation):
    """Sunburst data for the ring next to a PO: courses inside, assessments outside, the rest to 100 empty."""
    courses = {}
    for part in explanation.by_assessment():
        courses.setdefault(part.course, []).append({
            "name": part.label,
            "value": float(part.contribution),
            # An f-string would bypass the active language's number format (#49).
            "label": f"{part.course} {part.label}: {number_format(display(part.contribution), 1)}",
        })
    data = [
        {"name": course, "children": children, "value": sum(c["value"] for c in children)}
        for course, children in courses.items()
    ]
    rest = 100 - float(explanation.score)
    if rest > 0:
        data.append({"name": "", "value": rest, "empty": True})
    return data


@login_required
def po_detail(request, student_id, po_code):
    """How one PO score was computed: what each grade contributed (#41)."""
    student, own_profile, enrollments = _profile_scope(request, student_id)
    from_report = _from_report(request, student)
    explanation = explain_po(student, po_code, enrollments)
    if explanation is None:
        raise Http404

    grades = explanation.by_assessment()
    multi_course = len({p.course for p in grades}) > 1
    lo_by_key = {lo.key: lo for lo in explanation.los}
    links = []
    for lo in explanation.los:
        for leaf, weight in lo.inputs:
            links.append({"from": _grade_name(leaf, grades, multi_course), "to": _lo_name(lo, multi_course),
                          "weight": float(lo.share * weight)})
        links.append({"from": _lo_name(lo, multi_course), "to": po_code, "weight": float(lo.share)})
    grades_column, los_column = _("Grades"), _("Learning outcomes")
    points = (
        [{"column": grades_column, "name": _grade_name(p.key, grades, multi_course), "score": float(p.score)}
         for p in grades]
        + [{"column": los_column, "name": _lo_name(lo, multi_course), "score": float(lo.score)}
           for lo in lo_by_key.values()]
        + [{"column": po_code, "name": po_code, "score": float(explanation.score)}]
    )

    return render(request, "grading/po_detail.html", {
        "student": student,
        "own_profile": own_profile,
        "po_code": po_code,
        "po_name": outcome_names().get(po_code, ""),
        "score": display(explanation.score),
        "thin": len(grades) < MIN_ASSESSMENTS_FOR_SCORE,
        "grades": [
            {"part": p, "name": _grade_name(p.key, grades, multi_course), "percent": display(p.score),
             "weight": display(p.share * 100), "contribution": display(p.contribution)}
            for p in grades
        ],
        "replaced": [
            {"course": course, "name": name, "percent": display(score), "makeup": makeup, "makeup_percent": display(makeup_score)}
            for course, name, score, makeup, makeup_score in explanation.replaced
        ],
        "los": [
            {"part": lo, "name": _lo_name(lo, multi_course), "score": display(lo.score),
             "weight": display(lo.share * 100)}
            for lo in explanation.los
        ],
        "chart": {
            "points": points, "links": links, "po": po_code,
            "columns": [grades_column, los_column, po_code],
            # slope.js fills in the "%(…)s" tokens; the %% here is only so the
            # translated string keeps a literal "%" once this % substitutes
            # each token back onto itself, leaving the tokens for slope.js.
            "link_title": _("%(from)s to %(to)s: %(percent)s%% of %(po)s") % {
                "from": "%(from)s", "to": "%(to)s", "percent": "%(percent)s", "po": "%(po)s",
            },
        },
        "from_report": from_report,
        "nav": "home" if own_profile else None,
    })


def _grade_name(leaf, grades, multi_course):
    part = next(p for p in grades if p.key == leaf)
    return f"{part.course} {part.label}" if multi_course else part.label


def _lo_name(lo, multi_course):
    return f"{lo.course} {lo.label}" if multi_course else lo.label


PREVIEW_SALT = "grade-import-preview"
IMPORT_ATTEMPTS = 3
PREVIEW_MAX_AGE = 15 * 60


@login_required
def grade_import(request, assessment_id):
    """Import grades for one assessment from one or more CSV files (#13).

    "Import" saves the files right away. "Preview" saves nothing; it lists
    the changes and the enrolled students missing from every file, and the
    instructor can mark those absent before confirming. Each POST runs in one
    SERIALIZABLE transaction (docs/decisions/0008), so any error saves
    nothing. Only the offering's instructors get past the 404.
    """
    if request.method != "POST":
        return _import_page(request, _gradable_assessment(request, assessment_id))

    is_grid_request = request.content_type == "application/json"
    if request.POST.get("action") == "open_closed_term":
        assessment = _gradable_assessment(request, assessment_id)
        _open_term(request, assessment.offering)
        return redirect("grade_import", assessment_id=assessment.pk)
    if _closed_and_not_opened(request, _gradable_assessment(request, assessment_id).offering):
        message = _("This term is closed. Open it for editing on this page first.")
        if is_grid_request:
            return JsonResponse({"message": message}, status=409)
        return _import_page(request, _gradable_assessment(request, assessment_id), errors=[message], status=409)

    # SERIALIZABLE also refuses a transaction that only shares index pages
    # with another one, such as two courses importing in the same term. The
    # whole request runs again from the start, so a retry is safe; a real
    # clash with the same grades still ends in the message below.
    for attempt in range(IMPORT_ATTEMPTS):
        for uploaded in request.FILES.getlist("csv_file"):
            uploaded.seek(0)
        try:
            with serializable_transaction():
                assessment = _gradable_assessment(request, assessment_id)
                with grade_change_actor(request.user, using=assessment._state.db):
                    if is_grid_request:
                        return _save_pasted_grades(request, assessment)
                    if request.POST.get("action") == "confirm":
                        return _confirm_preview(request, assessment)
                    return _upload(request, assessment)
        except OperationalError as error:
            if not is_serialization_failure(error):
                raise
        if request.POST.get("action") == "import" and _already_saved(request, _gradable_assessment(request, assessment_id)):
            break
        time.sleep(random.uniform(0.05, 0.2) * (attempt + 1))

    if is_grid_request:
        return JsonResponse(
            {"message": _("Grades changed while you were saving. Reload the page and try again.")},
            status=409,
        )
    assessment = _gradable_assessment(request, assessment_id)
    if request.POST.get("action") == "import" and _already_saved(request, assessment):
        # Usually a double click: the first request saved this very file (#103).
        return _import_page(request, assessment, already_saved=True)
    return _import_page(
        request,
        assessment,
        errors=[_("Someone changed these grades at the same time, so nothing was saved. Choose the files again.")],
        status=409,
    )


def _already_saved(request, assessment):
    """Do the stored grades already hold exactly what the uploaded files say?"""
    files = request.FILES.getlist("csv_file")
    for uploaded in files:
        uploaded.seek(0)
    enrollments = {e.student.username: e for e in assessment.offering.enrollments.select_related("student")}
    parsed = parse_grade_files(files, assessment, enrollments)
    if parsed.errors or not parsed.rows:
        return False
    stored = {g.enrollment_id: (g.status, g.score) for g in assessment.term_grades()}
    return all(stored.get(e.pk) == (Grade.Status.GRADED, score) for e, score in parsed.rows)


CLOSED_TERM_SESSION_KEY = "opened_closed_terms"


def is_closed_term(offering):
    """A term older than the newest one with courses: its grades are final (audit, December 4).

    The model has no "closed" flag; the newest term with offerings is the one
    being taught, so everything before it has ended.
    """
    newest = (
        Term.objects.filter(offerings__isnull=False)
        .annotate(season_order=Case(
            When(season=Term.Season.FALL, then=Value(3)),
            When(season=Term.Season.SUMMER, then=Value(2)),
            default=Value(1),
            output_field=IntegerField(),
        ))
        .order_by("-year", "-season_order")
        .first()
    )
    return newest is not None and offering.term_id != newest.pk


def _closed_and_not_opened(request, offering):
    """Closed term the instructor has not opened in this session: every save is refused."""
    opened = request.session.get(CLOSED_TERM_SESSION_KEY, [])
    return offering.pk not in opened and is_closed_term(offering)


def _open_term(request, offering):
    opened = set(request.session.get(CLOSED_TERM_SESSION_KEY, []))
    opened.add(offering.pk)
    request.session[CLOSED_TERM_SESSION_KEY] = sorted(opened)


def _closed_term_refusal(request, offering):
    """The page every write to a closed term gets until the instructor opens it, or None."""
    if not _closed_and_not_opened(request, offering):
        return None
    return render(
        request, "grading/closed_term.html",
        {"offering": offering, "next": request.get_full_path(), "nav": "home"}, status=409,
    )


@login_required
@require_POST
def open_closed_term(request, offering_id):
    """Open a closed term's offering for editing in this session, then go back."""
    offering = get_object_or_404(grade_entry_offerings(request.user), pk=offering_id)
    _open_term(request, offering)
    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect("home")
    return redirect(next_url)


def _gradable_assessment(request, assessment_id):
    return get_object_or_404(
        Assessment.objects.select_related("offering__course", "offering__term"),
        pk=assessment_id,
        offering__in=grade_entry_offerings(request.user),
    )


def _shown(grade):
    """A grade as the grid shows it, in the page's language."""
    # number_format(), not an f-string: it should read like every other number (#49).
    return _("absent") if grade.status == Grade.Status.ABSENT else number_format(grade.score.normalize())


def _mark(grade):
    """A grade as the grid sends it back, so that a save knows which grade the instructor was looking at."""
    if grade is None:
        return ""
    return "absent" if grade.status == Grade.Status.ABSENT else f"{grade.score.normalize():f}"


def _import_page(request, assessment, status=200, **context):
    enrollments = assessment.offering.enrollments.select_related("student").order_by("student__username")
    current = {grade.enrollment_id: grade for grade in assessment.term_grades()}
    paste_rows = [
        {"id": index, "student_number": e.student.username, "score": ""}
        for index, e in enumerate(enrollments)
    ]
    # Name and current grade follow the student number, so after a
    # two column paste the instructor still sees whose row it is.
    paste_students = {
        e.student.username: {
            "name": e.student.get_full_name(),
            "current": _shown(current[e.pk]) if e.pk in current else "", "mark": _mark(current.get(e.pk)),
        }
        for e in enrollments
    }

    closed = _closed_and_not_opened(request, assessment.offering)
    saved = bool(context.get("saved_count") or context.get("absent_count"))

    return render(
        request,
        "grading/grade_import.html",
        {
            "assessment": assessment,
            "nav": "home",
            "paste_rows": paste_rows,
            "paste_students": paste_students,
            "graded_count": len(current),
            "calculator": json.dumps({
                "text": f"{len(current)}/{len(paste_rows)}", "tone": "good",
                "act": "lock" if closed else "five" if saved else "think" if context.get("preview_token") else "",
            }),
            "grid_strings": _grid_strings(),
            "closed_term": closed,
            **context,
        },
        status=status,
    )


def _grid_strings():
    """Text for the paste-grades grid (grading/grade_paste.js), translated per request (#49).

    "%(n)s" is a placeholder the grid fills in with the actual count; it is
    not a Python % operation, so the literal text reaches the template.
    """
    return {
        "could_not_load": _("The grade grid could not load."),
        "student_number": _("Student number"),
        "name": _("Name"),
        "current": _("Current"),
        "score": _("New mark"),
        "type_here": _("Type"),
        "absent": _("Absent"),
        "delete": _("Delete the mark"),
        "will_absent": _("absent"),
        "will_delete": _("will be deleted"),
        "changed_one": _("%(n)s change saved."),
        "changed_other": _("%(n)s changes saved."),
        "typed_one": _("%(n)s mark typed, not saved yet."),
        "typed_other": _("%(n)s marks typed, not saved yet."),
        "click_or_tab": _("Click or Tab to the cell where the paste should start."),
        "paste_one_column": _("Paste one score column into a score cell."),
        "paste_two_columns": _("Paste student numbers and scores into a student number cell."),
        "does_not_fit": _("The pasted rows do not fit below the selected cell."),
        "rows_pasted": _("%(n)s rows pasted. Check the student numbers before saving."),
        "saving": _("Saving…"),
        "grade_saved_one": _("%(n)s grade saved."),
        "grade_saved_other": _("%(n)s grades saved."),
        "nothing_saved": _("Nothing was saved. Fix the highlighted cells and try again."),
        "save_unconfirmed": _("The save could not be confirmed. Check the grades before retrying."),
    }

def _upload(request, assessment):
    files = request.FILES.getlist("csv_file")
    if not files:
        return _import_page(request, assessment, errors=[_("Choose at least one CSV file.")])

    enrollments = {e.student.username: e for e in assessment.offering.enrollments.select_related("student")}
    parsed = parse_grade_files(files, assessment, enrollments)
    if parsed.errors:
        return _import_page(request, assessment, errors=parsed.errors)

    if request.POST.get("action") == "preview":
        return _preview(request, assessment, enrollments, parsed)

    _save_scores(assessment, [(e.pk, score) for e, score in parsed.rows])
    return _import_page(request, assessment, saved_count=len(parsed.rows))

def _save_pasted_grades(request, assessment):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"message": _("Invalid grade grid data.")}, status=400)

    rows = payload.get("rows") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or not isinstance(row.get("student_number"), str)
        or not isinstance(row.get("score"), str)
        or not isinstance(row.get("seen", ""), str)
        or row.get("do", "") not in ("", "absent", "delete")
        for row in rows
    ):
        return JsonResponse({"message": _("Invalid grade grid data.")}, status=400)

    enrollments = {
        enrollment.student.username: enrollment
        for enrollment in assessment.offering.enrollments.select_related("student")
    }
    scores, errors = validate_pasted_grades(rows, assessment, enrollments)
    marked = {row["student_number"].strip(): row["do"] for row in rows if row.get("do")}
    if any(number not in enrollments for number in marked):
        return JsonResponse({"message": _("Invalid grade grid data.")}, status=400)

    if errors:
        return JsonResponse({"errors": errors}, status=400)
    if not scores and not marked:
        return JsonResponse({"message": _("Enter at least one score.")}, status=400)
    if changed := _changed_since(rows, assessment, enrollments):
        return JsonResponse({
            "errors": changed,
            "message": _("Nothing was saved: a mark changed after you opened this page. Look at the marked rows; saving again replaces them."),
        }, status=409)

    _save_scores(assessment, scores)
    for number, do in marked.items():
        _mark_row(assessment, enrollments[number], do)
    return JsonResponse({"saved_count": len(scores) + len(marked)})


def _mark_row(assessment, enrollment, do):
    """Absent, or no grade at all. One by one, so that the signals and the grade history see it."""
    if do == "absent":
        Grade.objects.update_or_create(
            assessment=assessment, enrollment=enrollment, term_id=assessment.offering.term_id,
            defaults={"score": 0, "status": Grade.Status.ABSENT},
        )
    elif grade := assessment.term_grades().filter(enrollment=enrollment).first():
        grade.delete()

def _changed_since(rows, assessment, enrollments):
    """The typed rows whose grade is no longer the one the page showed: somebody else saved in between.

    Runs in the SERIALIZABLE transaction of the save, so nothing can slip in after the check.
    """
    stored = {grade.enrollment_id: grade for grade in assessment.term_grades()}
    changed = []
    for index, row in enumerate(rows):
        if "seen" not in row or not (row["score"].strip() or row.get("do")):
            continue
        wanted = {"absent": "absent", "delete": ""}.get(row.get("do")) if row.get("do") else _plain(row["score"])
        grade = stored.get(enrollments[row["student_number"].strip()].pk)
        if _mark(grade) in (row["seen"], wanted):
            continue
        shown = _shown(grade) if grade else ""
        changed.append({
            "row": index, "field": "score", "current": shown, "mark": _mark(grade),
            "message": _("Now %(mark)s") % {"mark": shown} if grade else _("Its mark was deleted"),
        })
    return changed


def _plain(text):
    return f"{Decimal(text.strip().replace(',', '.')).normalize():f}"


def _preview(request, assessment, enrollments, parsed):
    existing = {g.enrollment_id: g for g in assessment.term_grades()}
    changes = []
    for enrollment, score in parsed.rows:
        old = existing.get(enrollment.pk)
        if old is not None and (old.status, old.score) != (Grade.Status.GRADED, score):
            # number_format(), not %s: a Decimal's str() ignores the active language (#49).
            shown = _("absent") if old.status == Grade.Status.ABSENT else number_format(old.score, 2)
            changes.append(_("%(username)s: %(old)s to %(new)s") % {
                "username": enrollment.student.username, "old": shown, "new": number_format(score, 2),
            })

    missing = sorted(enrollments.keys() - parsed.locations.keys())
    # A student who already has a grade keeps it; only the rest can be marked absent.
    absent_candidates = [n for n in missing if enrollments[n].pk not in existing]
    kept = [n for n in missing if enrollments[n].pk in existing]

    token = signing.dumps({
        "assessment_id": assessment.pk,
        "user_id": request.user.pk,
        "max_score": str(assessment.max_score),
        "enrollment_ids": sorted(e.pk for e in enrollments.values()),
        "grades": grades_fingerprint(assessment),
        "scores": [[e.pk, str(score)] for e, score in parsed.rows],
        "absent_candidates": {n: enrollments[n].pk for n in absent_candidates},
    }, salt=PREVIEW_SALT)

    return _import_page(
        request, assessment,
        preview_token=token,
        preview_count=len(parsed.rows),
        changes=changes,
        absent_candidates=absent_candidates,
        kept=kept,
        warnings=check_scores(assessment, parsed.rows),
    )


def _confirm_preview(request, assessment):
    try:
        preview = signing.loads(request.POST.get("preview_token", ""), salt=PREVIEW_SALT, max_age=PREVIEW_MAX_AGE)
    except signing.BadSignature:
        preview = None

    if preview is None or preview["assessment_id"] != assessment.pk or preview["user_id"] != request.user.pk:
        error = _("The preview is invalid or has expired. Preview the files again.")
    elif preview["max_score"] != str(assessment.max_score):
        error = _("The maximum score of this assessment changed. Preview the files again.")
    elif preview["enrollment_ids"] != sorted(assessment.offering.enrollments.values_list("pk", flat=True)):
        error = _("Enrollments in this course changed. Preview the files again.")
    elif preview["grades"] != grades_fingerprint(assessment):
        error = _("Grades for this assessment changed after the preview, or it was already saved. Preview again.")
    elif not set(request.POST.getlist("absent_students")) <= preview["absent_candidates"].keys():
        error = _("Only students suggested in the preview can be marked absent.")
    else:
        error = None
    if error is None:
        # The token is signed, so this only fails if SECRET_KEY leaked; check anyway.
        enrolled = set(preview["enrollment_ids"])
        scores = []
        for enrollment_id, raw in preview["scores"]:
            score, problem = validate_score(raw, assessment.max_score)
            if problem or enrollment_id not in enrolled:
                error = _("The preview is invalid or has expired. Preview the files again.")
                break
            scores.append((enrollment_id, score))
    if error:
        return _import_page(request, assessment, errors=[error])

    _save_scores(assessment, scores)
    absent = sorted(set(request.POST.getlist("absent_students")))
    for number in absent:
        # create(), not bulk_create(): the post_save signal refreshes the report views.
        Grade.objects.create(
            assessment=assessment,
            enrollment_id=preview["absent_candidates"][number],
            status=Grade.Status.ABSENT,
            score=0,
        )
    return _import_page(request, assessment, saved_count=len(scores), absent_count=len(absent))


def _save_scores(assessment, scores):
    # With the term in the lookup only that term's partition is read (#33).
    term_id = assessment.offering.term_id
    for enrollment_id, score in scores:
        Grade.objects.update_or_create(
            assessment=assessment,
            enrollment_id=enrollment_id,
            term_id=term_id,
            defaults={
                "score": score,
                "status": Grade.Status.GRADED,
            },
        )


ALMS_PREVIEW_SALT = "grading.alms_grade_import"


@login_required
@require_http_methods(["GET", "POST"])
def alms_grade_import(request, offering_id):
    offering = get_object_or_404(
        grade_entry_offerings(request.user).select_related("course", "term"),
        pk=offering_id,
    )
    action = request.POST.get("action")

    if request.method == "POST" and action == "confirm":
        return _closed_term_refusal(request, offering) or _confirm_alms_import(request, offering)

    loader_path = getattr(settings, "ALMS_GRADEBOOK_LOADER", None)
    if not loader_path:
        return _alms_page(
            request, offering,
            errors=[_("ALMS gradebook access has not been configured.")],
            status=503,
        )

    # Load remote data outside the database transaction.

    try:
        items = import_string(loader_path)(offering)
    except ALMSError as error:
        return _alms_page(request, offering, errors=[str(error)], status=502)

    if not items:
        return _alms_page(
            request, offering,
            errors=[_("ALMS returned no supported grade items for this course.")],
        )

    if request.method == "GET":
        return _alms_page(request, offering, items=items)

    if action != "preview":
        return _alms_page(request, offering, items=items, status=400)

    item_ids = {item["id"] for item in items}
    mappings = {item_id: request.POST.get(f"item_{item_id}", "") for item_id in item_ids}

    # Use one consistent snapshot for the displayed values and the fingerprints.
    with serializable_transaction():
        assessments = {str(a.pk): a for a in offering.assessments.all()}
        enrollments = {
            e.student.username: e
            for e in offering.enrollments.select_related("student")
        }
        rows, errors, batches, unmatched_items = build_preview(items, mappings, assessments, enrollments)
        token = None
        if batches and not errors:
            token = signing.dumps({
                "user_id": request.user.pk,
                "offering_id": offering.pk,
                "enrollment_ids": sorted(e.pk for e in enrollments.values()),
                "batches": batches,
            }, salt=ALMS_PREVIEW_SALT, compress=True)

    counts = Counter(row["code"] for row in rows)
    return _alms_page(
        request, offering,
        items=items, errors=errors, preview_token=token,
        previewed=True,
        rows=[row for row in rows if row["code"] not in {"unchanged", "skipped"}],
        unmatched_items=unmatched_items,
        save_count=counts["new"] + counts["changed"],
        counts=counts,
        selected=[
            (item_id, assessment_id)
            for item_id, assessment_id in mappings.items()
        ],
    )


def _alms_page(request, offering, status=200, **context):
    selected = dict(context.pop("selected", ()))
    items = context.pop("items", ())
    return render(
        request,
        "grading/alms_grade_import.html",
        {
            "offering": offering,
            "assessments": offering.assessments.order_by("name", "pk"),
            "items": [
                {**item, "selected_assessment": selected.get(item["id"], "")}
                for item in items
            ],
            "nav": "home",
            **context,
        },
        status=status,
    )


def _alms_already_saved(preview, assessments):
    """Do the stored grades already hold every score of this preview?"""
    for batch in preview["batches"]:
        assessment = assessments.get(batch["assessment_id"])
        if assessment is None:
            return False
        stored = {g.enrollment_id: (g.status, g.score) for g in assessment.term_grades()}
        if any(
            stored.get(enrollment_id) != (Grade.Status.GRADED, Decimal(score))
            for enrollment_id, score in batch["scores"]
        ):
            return False
    return True


def _confirm_alms_import(request, offering):
    try:
        preview = signing.loads(
            request.POST.get("preview_token", ""),
            salt=ALMS_PREVIEW_SALT,
            max_age=PREVIEW_MAX_AGE,
        )
    except signing.BadSignature:
        preview = None

    if (
            preview is None
            or preview["user_id"] != request.user.pk
            or preview["offering_id"] != offering.pk
    ):
        return _alms_page(
            request, offering,
            errors=[_("The preview is invalid or has expired. Preview again.")],
            status=400,
        )

    try:
        with serializable_transaction():
            # Recheck permission in the transaction that writes the grades.
            offering = get_object_or_404(grade_entry_offerings(request.user), pk=offering.pk)
            enrollments = sorted(offering.enrollments.values_list("pk", flat=True))
            assessments = offering.assessments.in_bulk(
                [batch["assessment_id"] for batch in preview["batches"]]
            )

            stale = enrollments != preview["enrollment_ids"] or any(
                batch["assessment_id"] not in assessments
                or assessment_snapshot(assessments[batch["assessment_id"]]) != batch["snapshot"]
                for batch in preview["batches"]
            )
            if stale:
                if _alms_already_saved(preview, assessments):
                    # Usually a double click: the first request saved this very preview (#103).
                    return _alms_page(request, offering, already_saved=True)
                return _alms_page(
                    request, offering,
                    errors=[_("Grades, enrollments, or assessments changed. Preview again.")],
                    status=409,
                )

            saved_count = 0
            with grade_change_actor(request.user, using=offering._state.db):
                for batch in preview["batches"]:
                    assessment = assessments[batch["assessment_id"]]
                    scores = [
                        (enrollment_id, Decimal(score))
                        for enrollment_id, score in batch["scores"]
                    ]
                    _save_scores(assessment, scores)
                    saved_count += len(scores)
    except OperationalError as error:
        if not is_serialization_failure(error):
            raise
        return _alms_page(
            request, offering,
            errors=[_("Grades changed while saving. Nothing was saved. Preview again.")],
            status=409,
        )

    return _alms_page(request, offering, saved_count=saved_count)


@require_POST
def demo_switch(request, role):
    """Sign in as the demo student, instructor or head (#46).

    Only with DEMO=1; otherwise the URL does not exist. POST with CSRF, so a
    link on another site cannot switch someone's session.
    """
    if not settings.DEMO:
        raise Http404
    user = demo_user(role)
    if user is None:
        raise Http404
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    # Only the instructor's button carries the page that was asked for: its links go to class pages.
    asked = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(asked, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(asked)
    return redirect("home")


def csrf_failure(request, reason=""):
    """A form sent from a page that went stale, usually because a sign in in another tab renewed the token.

    Django's own page is a bare English error. This one says what happened, and for the demo switcher it
    shows the same button again with a fresh token, so one more click signs in.
    """
    role = None
    if settings.DEMO:
        try:
            match = resolve(request.path_info)
        except Resolver404:
            match = None
        if match is not None and match.url_name == "demo_switch":
            role = match.kwargs.get("role")
    back = request.META.get("HTTP_REFERER", "")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        back = ""
    return render(request, "403_csrf.html", {"retry_role": role, "back": back}, status=403)


# Learning outcomes and LO-PO levels from the Bologna catalogue (#85, #86, #87)

SYLLABUS_SALT = "grading.syllabus_import"
MAX_LOS = 20


def _outcome_fingerprint(offering):
    """What the offering's LOs and levels are now: a preview confirmed after a change elsewhere is refused."""
    rows = sorted(
        (lo.code, lo.description, tuple(sorted((w.component_id, w.weight) for w in lo.po_weights.all())))
        for lo in offering.learning_outcomes.prefetch_related("po_weights")
    )
    return hashlib.sha256(repr(rows).encode()).hexdigest()


def _po_number(code):
    digits = re.search(r"\d+", code)
    return int(digits.group()) if digits else None


def _program_outcomes():
    pos = [po for po in ProgramOutcome.objects.prefetch_related("components") if _po_number(po.code) is not None]
    return sorted(pos, key=lambda po: _po_number(po.code))


@login_required
def syllabus_import(request, offering_id):
    """Set an offering's LOs and LO-PO levels from its Bologna catalogue page.

    Reading the catalogue (or an uploaded copy of the page) saves nothing: the
    instructor sees every LO and level, fixes them, and only "Save" writes, in
    one transaction. LOs are matched by code (LO1, LO2, ...): their text and
    levels are replaced, other LOs and every assessment weight stay. A level
    for a PO goes to each of its components. Only the offering's instructors
    get past the 404.
    """
    offering = get_object_or_404(
        CourseOffering.objects.select_related("course", "term"),
        pk=offering_id,
        pk__in=grade_entry_offerings(request.user).values("pk"),
    )
    pos = _program_outcomes()
    if request.method != "POST":
        return _syllabus_page(request, offering, pos)

    action = request.POST.get("action")
    if action == "save":
        return _closed_term_refusal(request, offering) or _save_syllabus(request, offering, pos)
    try:
        if action == "upload":
            uploaded = request.FILES.get("page")
            if uploaded is None:
                raise CatalogueError(_("Choose the saved course page first."))
            if uploaded.size > bologna.MAX_PAGE_SIZE:
                raise CatalogueError(_("The file is larger than 10 MB."))
            syllabus = bologna.parse_course_page(bologna.decode_page(uploaded.read()))
        else:
            syllabus = bologna.fetch_course(offering.course.code, get_language() or "en")
    except CatalogueError as error:
        return _syllabus_page(request, offering, pos, errors=[str(error)], status=400)
    if len(syllabus.los) > MAX_LOS:
        syllabus.problems.append(_("Only the first %(n)s learning outcomes are shown.") % {"n": MAX_LOS})
        syllabus.los = syllabus.los[:MAX_LOS]

    numbers = {_po_number(po.code) for po in pos}
    for po in pos:
        if not po.components.all():
            syllabus.problems.append(
                _("%(po)s has no components yet, so its levels cannot be saved. Add them in the admin.") % {"po": po.code}
            )
    for missing in sorted(set(syllabus.pos) - numbers):
        syllabus.problems.append(
            _("The catalogue has P%(n)s, which is not a program outcome here; its levels are left out.") % {"n": missing}
        )
    if syllabus.code and syllabus.code.replace(" ", "").upper() != offering.course.code.replace(" ", "").upper():
        syllabus.problems.append(
            _("This page is for %(page)s, not %(course)s. Check it is the right course before saving.")
            % {"page": syllabus.code, "course": offering.course.code}
        )
    elif syllabus.title and syllabus.title.casefold() != offering.course.name.casefold() and syllabus.english:
        syllabus.problems.append(
            _("The catalogue calls this course %(page)s, here it is %(course)s. Check it is the same course before saving.")
            % {"page": syllabus.title, "course": offering.course.name}
        )
    current = {lo.code: lo.description for lo in offering.learning_outcomes.all()}
    rows = []
    for index, text in enumerate(syllabus.los):
        code = f"LO{index + 1}"
        rows.append({
            "index": index,
            "code": code,
            "text": text,
            "current": current.get(code),
            "levels": [(po, syllabus.levels.get((index, _po_number(po.code)))) for po in pos],
        })
    kept = sorted(set(current) - {row["code"] for row in rows})
    token = signing.dumps(
        {"offering": offering.pk, "user": request.user.pk, "fingerprint": _outcome_fingerprint(offering)},
        salt=SYLLABUS_SALT,
    )
    return _syllabus_page(request, offering, pos, syllabus=syllabus, rows=rows, kept=kept, token=token)


def _syllabus_page(request, offering, pos, status=200, **context):
    return render(request, "grading/syllabus_import.html", {
        "offering": offering,
        "pos": pos,
        "levels": range(1, 6),
        "current_los": offering.learning_outcomes.prefetch_related("po_weights__component__program_outcome"),
        **context,
    }, status=status)


def _save_syllabus(request, offering, pos):
    try:
        token = signing.loads(request.POST.get("token", ""), salt=SYLLABUS_SALT, max_age=60 * 60)
    except signing.BadSignature:
        token = None
    if not token or token.get("offering") != offering.pk or token.get("user") != request.user.pk:
        return _syllabus_page(request, offering, pos, errors=[_("The preview is invalid or has expired. Read the catalogue again.")], status=400)

    texts = request.POST.getlist("lo_text")[:MAX_LOS]
    errors = []
    levels = {}
    for index, text in enumerate(texts):
        if not text.strip():
            errors.append(_("LO%(n)s has no text.") % {"n": index + 1})
        for po in pos:
            raw = request.POST.get(f"level_{index}_{po.pk}", "")
            if raw == "":
                continue
            if raw not in {"1", "2", "3", "4", "5"}:
                errors.append(_("LO%(n)s, %(po)s: the level must be 1 to 5.") % {"n": index + 1, "po": po.code})
                continue
            levels[(index, po.pk)] = int(raw)
    if not texts:
        errors.append(_("There is no learning outcome to save."))
    if errors:
        return _syllabus_page(request, offering, pos, errors=errors, status=400)

    components = {po.pk: list(po.components.all()) for po in pos}
    with transaction.atomic():
        CourseOffering.objects.select_for_update().get(pk=offering.pk)
        if _outcome_fingerprint(offering) != token.get("fingerprint"):
            return _syllabus_page(request, offering, pos, errors=[
                _("The learning outcomes of this course changed after the preview. Read the catalogue again.")
            ], status=409)
        saved_levels = 0
        for index, text in enumerate(texts):
            lo, _created = LearningOutcome.objects.update_or_create(
                offering=offering, code=f"LO{index + 1}", defaults={"description": text.strip()},
            )
            # Only the POs on the form; a level for any other PO stays.
            lo.po_weights.filter(component__program_outcome__in=pos).delete()
            for po in pos:
                level = levels.get((index, po.pk))
                if level is None or not components[po.pk]:
                    continue
                saved_levels += 1
                for component in components[po.pk]:
                    LOPOWeight.objects.create(learning_outcome=lo, component=component, weight=level)
    return _syllabus_page(request, offering, pos, saved=len(texts), saved_levels=saved_levels)


@login_required
@require_POST
def add_makeup(request, assessment_id):
    """Add a makeup (bütünleme) for an assessment and go to its import page (#105, decision 0011).

    The makeup has the same maximum and LO weights as the assessment it
    replaces, so a student's makeup grade counts exactly where the final did.
    The weights can be changed afterwards. Only the offering's instructors.
    """
    replaced = _gradable_assessment(request, assessment_id)
    refusal = _closed_term_refusal(request, replaced.offering)
    if refusal:
        return refusal
    existing = Assessment.objects.filter(replaces=replaced).first()
    if existing is None:
        if replaced.replaces_id is not None:
            raise Http404
        names = set(replaced.offering.assessments.values_list("name", flat=True))
        name = "Makeup" if "Makeup" not in names else f"Makeup ({replaced.name})"
        with transaction.atomic():
            existing = Assessment.objects.create(
                offering=replaced.offering, name=name, max_score=replaced.max_score, replaces=replaced,
            )
            for weight in replaced.lo_weights.all():
                AssessmentLOWeight.objects.create(
                    assessment=existing, learning_outcome_id=weight.learning_outcome_id, weight=weight.weight,
                )
    return redirect("grade_import", existing.pk)


def _percent(weight):
    """0.3 as "30", 0.3333 as "33.33" (with the language's decimal mark)."""
    value = (weight * 100).quantize(Decimal("0.01"))
    return number_format(value.to_integral() if value == value.to_integral() else value.normalize())


def _weights_fingerprint(offering):
    rows = sorted(
        AssessmentLOWeight.objects.filter(assessment__offering=offering).values_list(
            "assessment_id", "learning_outcome_id", "weight",
        )
    )
    return hashlib.sha256(repr(rows).encode()).hexdigest()


def _measured_alike(los, stored):
    """Groups of LO codes whose weights are in the same proportions.

    Their scores are always equal, so they are not measured apart: 40 and 40
    on the Final and the Project is the same as 100 and 100.
    """
    groups = {}
    for lo in los:
        weights = {a: w.weight for (a, lo_id), w in stored.items() if lo_id == lo.pk}
        total = sum(weights.values())
        if total:
            key = tuple(sorted((a, (weight / total).quantize(Decimal("0.0001"))) for a, weight in weights.items()))
            groups.setdefault(key, []).append(lo.code)
    return [codes for codes in groups.values() if len(codes) > 1]


@login_required
def assessment_weights(request, offering_id):
    """Which assessment measures which LO, and how much: the grid behind every LO score.

    Rows are the offering's assessments, columns its LOs, each cell a weight
    from 0 to 100. Within an LO the weights are relative (services.weighted_mean),
    so 30 and 70 count like 0.3 and 0.7. An empty cell or 0 means the
    assessment does not feed that LO. Only the offering's instructors.
    """
    offering = get_object_or_404(
        CourseOffering.objects.select_related("course", "term"),
        pk=offering_id,
        pk__in=grade_entry_offerings(request.user).values("pk"),
    )
    assessments = list(offering.assessments.order_by("name"))
    los = list(offering.learning_outcomes.order_by("code"))
    stored = {
        (w.assessment_id, w.learning_outcome_id): w
        for w in AssessmentLOWeight.objects.filter(assessment__offering=offering)
    }
    errors, saved = [], None
    if request.method == "POST" and (refusal := _closed_term_refusal(request, offering)):
        return refusal
    if request.method == "POST":
        values = {}
        for a in assessments:
            for lo in los:
                raw = request.POST.get(f"w_{a.pk}_{lo.pk}", "").strip().replace(",", ".")
                if raw == "":
                    values[(a.pk, lo.pk)] = None
                    continue
                try:
                    number = Decimal(raw)
                except InvalidOperation:
                    number = None
                if number is None or not number.is_finite() or not 0 <= number <= 100:
                    errors.append(_("%(assessment)s, %(lo)s: enter a weight from 0 to 100.") % {"assessment": a.name, "lo": lo.code})
                    continue
                values[(a.pk, lo.pk)] = (number / 100).quantize(Decimal("0.0001")) or None
        if not errors:
            with transaction.atomic():
                # Two co-instructors saving at once: the second waits here, then
                # sees the first one's weights in the fingerprint.
                CourseOffering.objects.select_for_update().get(pk=offering.pk)
                if request.POST.get("fingerprint") != _weights_fingerprint(offering):
                    errors.append(_("The weights changed since this page was opened. Open it again."))
                    values = {}
                stored = {
                    (w.assessment_id, w.learning_outcome_id): w
                    for w in AssessmentLOWeight.objects.filter(assessment__offering=offering)
                }
                for key, weight in values.items():
                    current = stored.get(key)
                    if weight is None and current is not None:
                        current.delete()
                    elif weight is not None and current is None:
                        AssessmentLOWeight.objects.create(assessment_id=key[0], learning_outcome_id=key[1], weight=weight)
                    elif weight is not None and current.weight != weight:
                        current.weight = weight
                        current.save(update_fields=["weight"])
            saved = not errors
            stored = {
                (w.assessment_id, w.learning_outcome_id): w
                for w in AssessmentLOWeight.objects.filter(assessment__offering=offering)
            }
    rows = [
        {"assessment": a, "cells": [
            {"name": f"w_{a.pk}_{lo.pk}", "lo": lo,
             "value": request.POST.get(f"w_{a.pk}_{lo.pk}") if errors else (
                 _percent(stored[(a.pk, lo.pk)].weight) if (a.pk, lo.pk) in stored else "")}
            for lo in los
        ]}
        for a in assessments
    ]
    unmeasured = [lo.code for lo in los if not any((a.pk, lo.pk) in stored for a in assessments)]
    return render(request, "grading/assessment_weights.html", {
        "offering": offering,
        "los": los,
        "rows": rows,
        "unmeasured": unmeasured,
        "alike": _measured_alike(los, stored),
        "errors": errors,
        "saved": saved,
        "fingerprint": _weights_fingerprint(offering),
    }, status=400 if errors else 200)


@login_required
def search(request):
    """Results for the command palette (#53), only what the user may open."""
    # PostgreSQL text cannot hold a NUL byte; nobody types one.
    query = request.GET.get("q", "")[:100].replace("\x00", "")
    return JsonResponse({"results": palette.results(request.user, query)})
