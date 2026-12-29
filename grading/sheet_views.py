"""The mark sheet of a course on the page, the faculty's form in and out, and editing a syllabus and a file."""

import json
from pathlib import PurePath

from django.contrib.auth.decorators import login_required
from django.core.cache import caches
from django.core.exceptions import BadRequest
from django.db import IntegrityError
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.http import content_disposition_header
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from . import assistant, course_setup, course_syllabus, cover, marksheet
from .access import grade_entry_offerings, report_offerings
from .calendar_views import TYPES, _new_board, _problem, _sent
from .models import CourseFile
from .views import _closed_and_not_opened

UNDO_FOR = 60 * 60 * 12


def _taught(request, offering_id):
    return get_object_or_404(grade_entry_offerings(request.user).select_related("course", "term"), pk=offering_id)


def _readable(request, offering_id):
    return get_object_or_404(report_offerings(request.user).select_related("course", "term"), pk=offering_id)


def _closed(request, offering):
    return _problem(_("This term is closed. Open it for editing on this page first."), 409) if _closed_and_not_opened(request, offering) else None


def _body(request):
    try:
        data = json.loads(request.body)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise BadRequest
    return data


@login_required
@require_GET
def mark_sheet(request, offering_id):
    """The sheet; with ?json what is in it now, for papers a phone sends while the page is open.

    The head opens every course's sheet, but changes only those of the courses they teach.
    """
    offering = _readable(request, offering_id)
    looking = not grade_entry_offerings(request.user).filter(pk=offering.pk).exists()
    found = marksheet.state(offering, request.user)
    if "json" in request.GET:
        return JsonResponse(found)
    return render(request, "grading/mark_sheet.html", {
        "nav": "calendar", "offering": offering, "code": course_setup._spaced(offering.course.code), "sheet": found, "back": reverse("home"),
        "claude": assistant.enabled(), "phone": cover.enabled() and not looking, "looking": looking, "closed": looking or _closed_and_not_opened(request, offering),
        "undo": bool(caches["undo"].get(_kept(offering, request.user))),
    })


def _kept(offering, user):
    return f"sheet-before-{offering.pk}-{user.pk}"


@login_required
@require_POST
def mark_sheet_save(request, offering_id):
    """One change: {"do": "exam" | "add" | "delete" | "levels" | "grades" | "undo", ...}. Answers with the sheet as it is then."""
    offering = _taught(request, offering_id)
    if refusal := _closed(request, offering):
        return refusal
    data, more = _body(request), {}
    try:
        match data.get("do"):
            case "exam":
                marksheet.save_exam(offering, request.user, data)
            case "add":
                more["added"] = marksheet.add_exam(offering, data.get("name")).pk
            case "delete":
                marksheet.delete_exam(offering, data.get("exam"))
            case "levels":
                marksheet.save_levels(offering, data.get("levels"))
            case "grades":
                more["changed"] = marksheet.to_grades(offering, data.get("exam"))
            case "undo":
                if kept := caches["undo"].get(_kept(offering, request.user)):
                    marksheet.restore(offering, kept)
                    caches["undo"].delete(_kept(offering, request.user))
            case _:
                raise BadRequest
    except marksheet.Refused as why:
        return _problem(str(why), 422)
    except (IntegrityError, AttributeError, TypeError):
        return _problem(_("That could not be saved. Open the page again."), 422)
    return JsonResponse({"sheet": marksheet.state(offering, request.user), **more})


@login_required
@require_POST
def mark_sheet_upload(request, offering_id):
    """The faculty's form, filled in. First what it would do; with "sure" it is done."""
    offering = _taught(request, offering_id)
    if refusal := _closed(request, offering):
        return refusal
    sent, wrong = _sent(request)
    if wrong:
        return wrong
    if sent[1] != ".xlsx":
        return _problem(_("Bring the form as an Excel file, .xlsx. From Numbers: File, Export To, Excel."))
    exams = marksheet.preview(offering, sent[2])
    if not exams:
        return _problem(_("I did not find the tables of the form in this file. The blank form shows where they go."), 422)
    if "sure" not in request.POST:
        return JsonResponse({"exams": exams, "beside": marksheet.beside(offering, sent[2])})
    caches["undo"].set(_kept(offering, request.user), marksheet.snapshot(offering), UNDO_FOR)
    done = marksheet.bring(offering, request.user, sent[2], sent[0])
    return JsonResponse({"done": done, "sheet": marksheet.state(offering, request.user), "url": reverse("mark_sheet", args=[offering.pk])})


@login_required
@require_GET
def mark_form(request, offering_id):
    """The faculty's form as Excel: filled in, or blank with ?blank."""
    offering, blank = _readable(request, offering_id), "blank" in request.GET
    response = HttpResponse(marksheet.form(offering, blank), content_type=TYPES[".xlsx"])
    name = f"{offering.course.code}_{'Taslak' if blank else 'PC_Katki_Matrisleri'}_{offering.term.year}.xlsx"
    response["Content-Disposition"] = content_disposition_header(True, name)
    return response


@login_required
@require_POST
def syllabus_save(request, offering_id):
    """One part of the syllabus: {"part": "weeks" | "grading" | "outcomes" | "objective" | "reading", "rows" | "text"}."""
    offering = _taught(request, offering_id)
    if refusal := _closed(request, offering):
        return refusal
    try:
        course_syllabus.save(offering, _body(request))
    except marksheet.Refused as why:
        return _problem(str(why), 422)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def file_edit(request, file_id):
    """Rename a file, change what it is, or put a newer one in its place."""
    file = get_object_or_404(CourseFile.objects.defer("data"), pk=file_id, offering__in=grade_entry_offerings(request.user))
    fields = []
    if request.FILES.get("file"):
        sent, wrong = _sent(request)
        if wrong:
            return wrong
        name, ending, data = sent
        if problem := course_setup.no_room(len(data)):
            return _problem(problem)
        file.name, file.content_type, file.size, file.data, file.found = name, TYPES[ending], len(data), data, []
        fields += ["name", "content_type", "size", "data", "found"]
    kind = request.POST.get("kind", file.kind)
    if kind not in CourseFile.Kind.values:
        raise Http404
    if kind == CourseFile.Kind.SYLLABUS and file.content_type not in (TYPES[".pdf"], TYPES[".png"], TYPES[".jpg"]):
        return _problem(_("Upload the syllabus as a PDF or a picture, so that it can be read."))
    file.kind = kind
    if stem := " ".join(request.POST.get("name", "").split()):
        ending = PurePath(file.name).suffix
        file.name = f"{stem.removesuffix(ending)[:140]}{ending}"
    file.save(update_fields=[*fields, "kind", "name"])
    return _new_board(request, file=file.pk)
