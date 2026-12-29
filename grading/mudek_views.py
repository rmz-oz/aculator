"""The head's MÜDEK page: what is ready for the visit, what an evaluator asks, what changed, and the requests to instructors."""

from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import assistant, graduates, parts
from . import mudek as rulebook
from .access import HEAD, INSTRUCTOR, role_of
from .desk import desk
from .models import HeadRequest, ProgramOutcome
from .readiness import readiness, supports, trail


def _head(request):
    if role_of(request.user) != HEAD:
        raise Http404


@login_required
def mudek(request):
    _head(request)
    found = readiness(request.user)
    trails = trail(found["rows"], found["covered"])
    listed = rulebook.rules(found, trails)
    context = {
        "nav": "mudek", **found, "trails": trails, "rules": sorted(listed, key=lambda r: (r["ready"], r["by_hand"])), "news": rulebook.news(), "years": rulebook.years(found),
        "checked": rulebook.CHECKED, "documents": rulebook.DOCUMENTS, "official": rulebook.OFFICIAL, "to_fix": sum(not r["ready"] and not r["by_hand"] for r in listed),
        "supports": supports(found["rows"], found["covered"]), "sent": request.GET.get("sent"), "unknown": request.GET.get("unknown", "")[:200],
        "split_n": sum(o["split"] for o in found["split"]), "all_n": len(found["split"]), "saved_part": request.GET.get("part"),
    }
    for row in trails:
        row["official"] = rulebook.OFFICIAL.get(row["po"].code)
    if assistant.enabled():
        said = desk(request.user, found)
        said["words"].update({
            "state": " ".join(check["said"] for check in found["open"][:3]) or _("Everything on the list is ready."),
            "display": _("%(n)s of %(all)s ready") % {"n": found["ready"], "all": len(found["checks"])},
            "hint_icons": ["check", "ask", "edit"],
            "hints": [_("Are we ready for the visit?"), _("What would an evaluator ask first?"), _("Suggest an action for our lowest outcome")],
        })
        said["below"] = ["low"] if found["open"] else []
        context["desk"] = said
    return render(request, "grading/mudek.html", context)


@login_required
@require_POST
def requests_send(request):
    """One instructor gets the message the head has read. A newer one takes the place of an open one."""
    _head(request)
    to = get_object_or_404(get_user_model(), pk=request.POST.get("to") if request.POST.get("to", "").isdigit() else 0, groups__name__in=[INSTRUCTOR, HEAD])
    text = request.POST.get("text", "").strip()[:2000]
    if text:
        HeadRequest.objects.update_or_create(to=to, done_at=None, defaults={"text": text, "sent_by": request.user, "sent_at": timezone.now()})
    if (offering := request.POST.get("offering", "")).isdigit():  # asked for a syllabus on the Department page
        return redirect(f"{reverse('home')}?view=skills#syllabus-{offering}")
    return redirect(f"{reverse('mudek')}?sent={to.pk}#letter-{to.pk}")


@login_required
@require_POST
def request_done(request, request_id):
    """The instructor says that it is done; it leaves their first page."""
    ask = get_object_or_404(HeadRequest, pk=request_id, to=request.user)
    if ask.done_at is None:
        ask.done_at = timezone.now()
        ask.save(update_fields=["done_at"])
    return redirect("home")


@login_required
@require_POST
def parts_save(request):
    """Which part of an outcome each learning outcome shows; the first time, the outcome is split into MÜDEK's parts."""
    _head(request)
    po = get_object_or_404(ProgramOutcome, code=request.POST.get("po", ""))
    if "join" in request.POST:
        parts.join(po)
    else:
        parts.save(po, {int(key[3:]): request.POST.getlist(key) for key in request.POST if key.startswith("lo-") and key[3:].isdigit()})
    return redirect(f"{reverse('mudek')}?part={po.code}#part-{po.code}")


@login_required
@require_POST
def graduates_save(request):
    """The head's list of the graduating class: the ticked students and the numbers written below them."""
    _head(request)
    unknown = graduates.save([s for s in request.POST.getlist("student") if s.isdigit()], request.POST.get("add", "").replace(",", " ").split()[:500])
    return redirect(f"{reverse('mudek')}{'?' + urlencode({'unknown': ', '.join(unknown)}) if unknown else ''}#class")


@login_required
def graduates_excel(request):
    _head(request)
    found = graduates.graduates()
    if not found["students"]:
        raise Http404
    response = HttpResponse(graduates.workbook(found), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="aculator_class_of_{found["year"]}.xlsx"'
    response["Cache-Control"] = "private, no-store"
    return response
