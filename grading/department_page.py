"""The head's Department page in four parts: what waits, the outcomes, the courses, the files. The numbers come from department.py."""

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import assistant
from .access import HEAD, INSTRUCTOR, role_of
from .course_syllabus import department_syllabuses
from .department import overview
from .desk import desk
from .figures import outcome_map
from .late_marks import late_marks
from .models import CourseOffering, HeadRequest
from .readiness import ASKS
from .ring import FULL_TEXTS, outcome_names
from .target import set_target, target_history


def _teachers():
    return get_user_model().objects.filter(groups__name__in=(INSTRUCTOR, HEAD), is_active=True).distinct().order_by("first_name", "last_name", "username")


def _missing(user, syllabuses):
    """The courses without a syllabus, each with the message to its instructor. An open message is continued, not replaced."""
    rows = []
    for row in syllabuses:
        if row["known"]:
            continue
        offering = row["offering"]
        teachers = list(offering.instructors.all())
        to = next((t for t in teachers if t != user), None)
        item = {"offering": offering, "to": to, "own": user in teachers, "name": (to.first_name or to.username) if to else ""}
        if to:
            sent = HeadRequest.objects.filter(to=to, done_at=None).first()
            asks = ASKS["syllabus"](offering.course.code)
            item["sent"] = sent if sent and offering.course.code in sent.text else None
            item["text"] = sent.text if item["sent"] else f"{sent.text}\n{asks}" if sent else "\n".join(
                [_("Hello %(name)s,") % {"name": item["name"]}, asks, _("Could you add it? Thank you.")])
        rows.append(item)
    return rows


def department_page(request, terms):
    found, names = overview(), outcome_names()
    for row in found["rows"]:
        row["name"] = names.get(row["po"].code, "")
        row["text"] = FULL_TEXTS.get(row["po"].code) or row["po"].description
    late, syllabuses = late_marks(request.user), department_syllabuses()
    missing = _missing(request.user, syllabuses)
    known = {row["offering"].pk: row["known"] for row in syllabuses}
    for item in (item for group in terms for item in group["courses"]):
        item["known"] = known.get(item["offering"].pk)
    without = [row for row in found["below"] if not row["action"]]
    figure = outcome_map(found["terms"])
    context = {
        "department": found, "late": late, "missing": missing, "without": without, "with_action": [row for row in found["below"] if row["action"]],
        "todo": len(late) + len(missing) + len(without),
        "outcome_map": figure, "outcome_map_start": len(figure) - 1, "action_saved": request.GET.get("saved"),
        "teachers": _teachers(), "changes": target_history(),
    }
    if assistant.enabled():
        context["desk"] = desk(request.user, found)
    return context


def _head(request):
    if role_of(request.user) != HEAD:
        raise Http404


@login_required
@require_POST
def target_save(request):
    """The head changes the score every outcome should reach."""
    _head(request)
    value = request.POST.get("value", "").strip()
    if value.isascii() and value.isdigit() and 1 <= int(value) <= 100:
        set_target(int(value), request.user, request.POST.get("reason", ""))
    return redirect(f"{reverse('home')}?view=skills#target")


@login_required
@require_POST
def instructor_add(request, offering_id):
    """The head records who teaches a course that has nobody."""
    _head(request)
    offering = get_object_or_404(CourseOffering, pk=offering_id)
    pk = request.POST.get("teacher", "")
    teacher = _teachers().filter(pk=pk).first() if pk.isascii() and pk.isdigit() else None
    if teacher is None or offering.instructors.exists():
        return HttpResponseBadRequest()
    offering.instructors.add(teacher)
    return redirect(f"{reverse('home')}?view=skills#{'late-marks' if 'late' in request.POST else f'course-{offering.pk}'}")
