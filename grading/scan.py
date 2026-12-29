"""Read cover sheets with a phone (decision 0014).

aculator prints a cover sheet per student: a strip with a QR code at each end
and two boxes per question for the instructor's handwritten points, three for
the total. On the computer the instructor opens a session and shows its QR
code; the phone opens /s/<token>/, finds the two QR codes in the camera
image, straightens the strip between them, reads each box with a small digit
model and sends only the numbers and tiny crops of the boxes. The computer
page fills in as sheets come; the instructor corrects a cell, downloads the
table for Excel, or sends the totals to the import preview.
"""

import csv
import io
import json
from datetime import timedelta
from decimal import Decimal

import segno
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import cover, marksheet, workbook
from .access import grade_entry_offerings
from .calendar_views import _sent
from .models import Assessment, ScanSession, ScanSheet
from .scan_insight import MIN_SHEETS, forecast, questions, sheet_sum

# A phone link works for a day: one exam's pile, not a standing key.
SESSION_LIFE = timedelta(hours=24)
MAX_QUESTIONS = 10
MAX_POINTS = 99  # two boxes per question
QR_PREFIX = "ACU1"
CONFIDENT = 0.9  # under this the cell is marked for a look


def strip_layout(questions):
    """Where everything sits on the strip, in mm from the left QR code's top left corner.

    Two 30 mm QR codes, 150 mm apart, mark the strip. Questions go six to a
    row between them, the total sits at the right of the second row. The
    sheet template draws from this and the phone reads from it.
    """
    if not 1 <= questions <= MAX_QUESTIONS:
        raise ValueError(f"1 to {MAX_QUESTIONS} questions")
    box_w, box_h, gap, step = 7.5, 10.0, 1.0, 18.5
    rows = ((5.0, 0.0), (21.5, 16.5))  # (box top, label top) of each row
    groups = []
    for index in range(questions):
        row, col = divmod(index, 6)
        top, label = rows[row]
        left = 35.0 + col * step
        groups.append({
            "label": [left, label],
            "boxes": [[left + d * (box_w + gap), top, box_w, box_h] for d in range(2)],
        })
    total_left = 145.0 - (3 * box_w + 2 * gap)
    top, label = rows[1]
    groups.append({
        "label": [total_left, label],
        "boxes": [[total_left + d * (box_w + gap), top, box_w, box_h] for d in range(3)],
        "total": True,
    })
    return {"qr": [[0.0, 0.0, 30.0], [150.0, 0.0, 30.0]], "groups": groups, "width": 180.0, "height": 32.0}


def qr_text(assessment, student_number, questions, side):
    return f"{QR_PREFIX}:{assessment.pk}:{questions}:{side}:{student_number}"


def qr_svg(text, size_mm):
    """An inline SVG of the QR code, symbol only, exactly size_mm wide."""
    code = segno.make(text, error="m", micro=False)
    out = io.BytesIO()
    code.save(out, kind="svg", border=0, xmldecl=False, svgns=True, nl=False, unit="mm",
              scale=size_mm / code.symbol_size(border=0)[0], dark="#000")
    return out.getvalue().decode()


def _instructor_assessment(request, assessment_id):
    return get_object_or_404(
        Assessment.objects.select_related("offering__course", "offering__term"),
        pk=assessment_id, offering__in=grade_entry_offerings(request.user),
    )


def _instructor_session(request, token):
    session = get_object_or_404(ScanSession.objects.select_related("assessment__offering__course",
                                                                   "assessment__offering__term"), token=token)
    if not grade_entry_offerings(request.user).filter(pk=session.assessment.offering_id).exists():
        raise Http404
    return session


def _phone_session(token):
    session = get_object_or_404(ScanSession.objects.select_related("assessment__offering__course",
                                                                   "assessment__offering__term"), token=token)
    if timezone.now() - session.created_at > SESSION_LIFE:
        raise Http404
    return session


def _phone_url(request, session):
    """What the QR code says. A page opened as localhost still has to send the phone to this computer."""
    path = reverse("scan_phone", args=[session.token])
    return settings.PHONE_BASE_URL + path if settings.PHONE_BASE_URL else request.build_absolute_uri(path)


def parse_question_max(text):
    """"15, 17, 16" -> [15, 17, 16], or raise ValueError with a message for the form."""
    parts = [p.strip() for p in text.replace(";", ",").replace(" ", ",").split(",") if p.strip()]
    if not 1 <= len(parts) <= MAX_QUESTIONS:
        raise ValueError(_("Give the points of 1 to %(n)s questions.") % {"n": MAX_QUESTIONS})
    try:
        values = [int(p) for p in parts]
    except ValueError:
        raise ValueError(_("Write whole numbers separated by commas, such as 15, 17, 16.")) from None
    if any(not 1 <= v <= MAX_POINTS for v in values):
        raise ValueError(_("Each question can have 1 to %(n)s points: two boxes per question.") % {"n": MAX_POINTS})
    return values


@login_required
def scan_start(request, assessment_id):
    assessment = _instructor_assessment(request, assessment_id)
    if cover.enabled():
        # Nothing to fill in: the page opens with the code, on the table of today's pile if there is one.
        session = None if request.method == "POST" else assessment.scan_sessions.filter(
            covers=True, created_at__gt=timezone.now() - SESSION_LIFE / 2).order_by("-created_at").first()
        session = session or ScanSession.objects.create(
            assessment=assessment, created_by=request.user, question_max=[], covers=True)
        return redirect("scan_board", token=session.token)
    error, text = None, request.POST.get("questions", "")
    if request.method == "POST":
        try:
            question_max = parse_question_max(text)
        except ValueError as exc:
            error = str(exc)
        else:
            session = ScanSession.objects.create(assessment=assessment, created_by=request.user,
                                                 question_max=question_max)
            return redirect("scan_board", token=session.token)
    recent = assessment.scan_sessions.order_by("-created_at")[:5]
    max_score = int(assessment.max_score)
    suggestion = ", ".join(["20"] * 5) if max_score == 100 else str(max_score)
    return render(request, "grading/scan_start.html", {
        "assessment": assessment, "error": error, "questions": text or suggestion, "recent": recent,
        "max_questions": MAX_QUESTIONS,
    })


@login_required
@require_POST
def scan_connect(request, assessment_id):
    """A new table for an exam's cover pages, with the code that connects a phone to it (calendar.js)."""
    assessment = _instructor_assessment(request, assessment_id)
    if not cover.enabled():
        raise Http404
    session = ScanSession.objects.create(assessment=assessment, created_by=request.user, question_max=[], covers=True)
    url = _phone_url(request, session)
    return JsonResponse({
        "qr": qr_svg(url, 44), "phone": url,
        **{key: reverse(name, args=[session.token]) for key, name in (
            ("table", "scan_board"), ("rows", "scan_rows"), ("file", "scan_export"), ("read", "scan_cover_read"), ("post", "scan_sheet_post"))},
    })


@login_required
def scan_board(request, token):
    session = _instructor_session(request, token)
    phone_url = _phone_url(request, session)
    return render(request, "grading/scan_board.html", {
        "session": session, "assessment": session.assessment, "phone_qr": qr_svg(phone_url, 44), "min_sheets": MIN_SHEETS,
        "prints": not cover.enabled(), "source": marksheet.level_source(session.assessment),
        "has_questions": [q["max"] for q in session.assessment.questions] == session.question_max != [],
        "board": {
            "rows": reverse("scan_rows", args=[session.token]),
            "edit": reverse("scan_edit", args=[session.token]),
            "who": reverse("scan_who", args=[session.token]), "covers": session.covers,
            "levels": reverse("exam_levels", args=[session.assessment.pk]), "flow": marksheet.flow(session.assessment),
            "reread": reverse("scan_reread", args=[session.token]), "approve": reverse("scan_approve", args=[session.token]),
            "import": reverse("grade_import", args=[session.assessment.pk]),
            "question_max": session.question_max, "labels": session.labels,
            "max_score": float(session.assessment.max_score),
            "confident": CONFIDENT,
            "strings": {
                "check": _("The phone was not sure about this mark. Compare it with the paper."),
                "empty": _("No mark was read here. Look at the paper."),
                "over": _("{mark} is more than the {max} points of {part}. Look at the paper and type the right mark."),
                "total_differs": _("The paper says {total}, the marks add up to {sum}."),
                "total_check": _("The phone was not sure about the written total. Compare it with the paper."),
                "flow_about": _("{from} counts {level} of 5 in {to}"), "topics": _("Questions, class average"), "flow_short": [_("Questions"), _("LO"), _("PO")], "outcomes": _("Learning outcomes"), "programs": _("Program outcomes"),
                "levels_title": _("This is what {file} says"), "levels_pos": _("PO x LO, for the whole course"), "levels_use": _("Use it"), "leave": _("Not now"), "close": _("Close"),
                "levels_nothing": _("Measures nothing in the file: {what}"), "levels_unknown": _("This course has no {what}; those levels are left out."),
                "levels_other": _("Not a question of this exam: {what}"), "levels_changed": _("{n} PO x LO levels change, for every exam of the course."),
                "looking": _("We are looking at it"), "failed": _("That did not work. Try again."), "question": _("Question"),
                "number": _("Student number"), "name": _("Name"), "latest": [_("Number"), _("Name"), _("Mark")], "of": _("{mean} of {max}"), "cells": _("{n} to check"), "not_saved": _("It was not saved. Try again."), "waiting": _("Waiting for the first sheet."),
                "sheets": _("sheets read"), "to_check": _("cells to check"),
                "fix_first": _("Correct the cells over the maximum first. Rows:"),
                "reread": _("Read again"), "sure": _("Press once more: the row goes away and the phone reads the paper again."),
                "approve": _("Approve"), "n_approved": _("{n} approved"), "n_papers": _("Approved papers: {n}"), "all_approved": _("Papers read and approved: {n}. The marks are ready to download."), "back": _("Change"),
                "progress": _("%(read)s of %(enrolled)s students read."),
                "missing": _("Not read yet:"),
                "all_read": _("Every student is read."),
                "hard": _("hard for this class"),
                "separates": _("strong and weak students got about the same"),
            },
        },
    })


@login_required
def scan_sheets(request, token):
    session = _instructor_session(request, token)
    assessment = session.assessment
    n = len(session.question_max)
    layout = strip_layout(n)
    pages = []
    enrollments = assessment.offering.enrollments.select_related("student").order_by("student__username")
    only = request.GET.get("student")
    # The first N students, for a small class test or a trial run.
    first = request.GET.get("first", "")
    if first.isdigit():
        enrollments = enrollments[:int(first)]
    for enrollment in enrollments:
        number = enrollment.student.username
        if only and number != only:
            continue
        pages.append({
            "number": number, "name": enrollment.student.get_full_name(),
            "qr_left": qr_svg(qr_text(assessment, number, n, "L"), 30),
            "qr_right": qr_svg(qr_text(assessment, number, n, "R"), 30),
        })
    groups = []
    for index, group in enumerate(layout["groups"]):
        maximum = None if group.get("total") else session.question_max[index]
        groups.append({**group, "maximum": maximum, "number": index + 1})
    strips = request.GET.get("strips") == "1"
    # Labels: six strips to a page, cut apart and stuck on each exam's first page.
    sheets = [pages[i:i + 6] for i in range(0, len(pages), 6)] if strips else []
    return render(request, "grading/scan_sheets.html", {
        "session": session, "assessment": assessment, "pages": pages, "groups": groups,
        "strips": strips, "strip_pages": sheets,
    })


def scan_phone(request, token):
    session = _phone_session(token)
    if session.covers:
        return _cover_phone(request, session)
    n = len(session.question_max)
    return render(request, "grading/scan_phone.html", {
        "session": session, "assessment": session.assessment,
        "phone": {
            "post": reverse("scan_sheet_post", args=[session.token]),
            "model": static("grading/digits.json"), "wasm": static("vendor/zxing-reader-3.1.9.wasm"),
            "layout": strip_layout(n), "prefix": f"{QR_PREFIX}:{session.assessment.pk}:{n}:",
            "any_prefix": f"{QR_PREFIX}:", "question_max": session.question_max,
            "students": {e.student.username: e.student.get_full_name()
                         for e in session.assessment.offering.enrollments.select_related("student")},
            "strings": {
                "start": _("Start the camera"), "looking": _("Put an aculator cover sheet in the frame."),
                "one_code": _("I see one QR code. Show the whole strip, both codes."),
                "not_ours": _("This QR code is not from an aculator cover sheet."),
                "other_exam": _("This sheet belongs to another assessment or layout."),
                "not_enrolled": _("This student is not in the course."),
                "read": _("Read"), "sent": _("sent"), "failed": _("Not sent, it will try again."),
                "no_camera": _("The camera did not open. Take a photo instead."),
                "total_differs": _("the sum is not the written total"), "check": _("check"),
                "same": _("Already read. Show the next sheet."),
                "read_many": _("%(n)s sheets read"),
                "half": _("%(n)s more only half in view: show both codes."),
                "reading_photo": _("Reading the photo."),
                "kept": _("already in the table; to replace it, press Read again on the computer"), "photo_none": _("No cover sheet found in this photo."),
            },
        },
    })


def _cover_phone(request, session):
    return render(request, "grading/scan_cover.html", {"assessment": session.assessment, "phone": {
        "read": reverse("scan_cover_read", args=[session.token]), "post": reverse("scan_sheet_post", args=[session.token]),
        "strings": {
            "reading": _("Reading."), "sending": _("Sending."), "in_table": _("In the table."),
            "check": _("Please check:"), "or": _("%(a)s or %(b)s"), "empty": _("empty"),
            "total_differs": _("The total on the paper is %(n)s."),
            "kept": _("This student is already in the table."),
            "no_table": _("No marks table in this photo. Take the whole cover page."),
            "different": _("The marks table is not the same as on the first paper."),
            "failed": _("It could not be read."), "again": _("Try again"),
        },
    }})


@require_POST
def scan_cover_read(request, token):
    """One photo of an exam's cover page: {photo, width, height} -> what is written on it.

    The phone cuts the marks out of its own photo and sends the row like any other
    sheet; the photo is not kept here.
    """
    session = _phone_session(token)
    if not session.covers:
        raise Http404
    try:
        data = json.loads(request.body)
        head, photo = data["photo"].split(",", 1)
        width, height = int(data["width"]), int(data["height"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return HttpResponseBadRequest("bad photo")
    if head != "data:image/jpeg;base64":
        return HttpResponseBadRequest("bad photo")
    if not cover.allowed(session):
        return JsonResponse({"error": "failed"}, status=429)
    found = cover.read(photo, width, height)
    if found is None:
        return JsonResponse({"error": "failed"}, status=503)
    parts = found["parts"]
    if not parts or any(p["max"] is None for p in parts):
        return JsonResponse({"error": "no_table"}, status=422)
    with transaction.atomic():
        session = ScanSession.objects.select_for_update().get(pk=session.pk)
        if not session.question_max:  # the first paper says what the parts are
            session.parts, session.question_max = [p["part"] for p in parts], [p["max"] for p in parts]
            session.save(update_fields=["parts", "question_max"])
            if not session.assessment.questions:  # the exam gets its questions from its own cover
                session.assessment.questions = [{"name": p["part"], "topic": "", "max": p["max"], "los": {}} for p in parts]
                session.assessment.save(update_fields=["questions"])
    if [p["max"] for p in parts] != session.question_max:
        return JsonResponse({"error": "different"}, status=409)
    for part, label in zip(parts, session.labels, strict=True):
        part["part"] = label
    return JsonResponse(found)


def _next_paper(session):
    """A row name for a paper with neither a name nor a number on it."""
    taken, n = set(session.sheets.values_list("student_number", flat=True)), 1
    while (label := _("Paper %(n)s") % {"n": n}) in taken:
        n += 1
    return label


def _whole(value):
    """A mark as a number: 7.5 stays, 7.0 is 7."""
    value = float(value)
    return int(value) if value.is_integer() else round(value, 2)


@require_POST
def scan_sheet_post(request, token):
    """The phone sends one sheet: {student, scores, confidence, total, crops}."""
    session = _phone_session(token)
    try:
        data = json.loads(request.body)
        number, name = str(data["student"])[:150], str(data.get("name", ""))[:150] if session.covers else ""
        n = len(session.question_max)
        scores = [None if s is None else _whole(s) for s in data["scores"]]
        confidence = [max(0.0, min(1.0, float(c))) for c in data["confidence"]]
        total = None if data.get("total") is None else _whole(data["total"])
        crops = [str(c)[:6000] for c in data.get("crops", [])][: n + 1]
    except (KeyError, TypeError, ValueError, OverflowError):
        return HttpResponseBadRequest("bad sheet")
    if len(scores) != n or len(confidence) != n + 1 or any(c and not c.startswith("data:image/png;base64,") for c in crops):
        return HttpResponseBadRequest("bad sheet")
    if any(s is not None and not 0 <= s <= MAX_POINTS for s in scores):
        return HttpResponseBadRequest("bad sheet")
    if session.covers:
        # The course list may not be here yet: the paper's own name and number make the row.
        number = number or name or _next_paper(session)
    elif not session.assessment.offering.enrollments.filter(student__username=number).exists():
        return JsonResponse({"error": "not_enrolled"}, status=404)
    # A sheet already in the table stays as read and corrected; the board's
    # "read again" button removes the row so the next read replaces it.
    _sheet, created = ScanSheet.objects.get_or_create(
        session=session, student_number=number,
        defaults={"name": name, "scores": scores, "confidence": confidence, "written_total": total, "crops": crops, "edited": []},
    )
    return JsonResponse({"ok": True, "already": not created})


def _rows(session):
    names = {e.student.username: e.student.get_full_name()
             for e in session.assessment.offering.enrollments.select_related("student")}
    out = []
    for sheet in session.sheets.order_by("-pk"):  # a corrected row stays where it is
        key = sheet.student_number
        out.append({
            "student": key, "name": names.get(key) or ("" if sheet.name == key else sheet.name),
            # A paper without a number goes by its name, or by "Paper 1".
            "number": "" if key == sheet.name or (session.covers and " " in key) else key, "in_class": key in names,
            "scores": sheet.scores, "confidence": sheet.confidence, "total": sheet.written_total,
            "crops": sheet.crops, "edited": sheet.edited, "approved": len(sheet.scores) in sheet.edited,
        })
    return out


@login_required
def scan_rows(request, token):
    session = _instructor_session(request, token)
    numbers = list(session.assessment.offering.enrollments.order_by("student__username")
                   .values_list("student__username", flat=True))
    read = set(session.sheets.values_list("student_number", flat=True))
    return JsonResponse({"rows": _rows(session), "columns": len(session.question_max), "labels": session.labels, "max": session.question_max, "enrolled": len(numbers),
                         "missing": [n for n in numbers if n not in read],
                         "questions": questions(session, list(session.sheets.all()))})


@login_required
def scan_stage(request, token):
    """The projector's view of a reading session (decision 0015)."""
    session = _instructor_session(request, token)
    phone_url = _phone_url(request, session)
    return render(request, "grading/scan_stage.html", {
        "session": session, "assessment": session.assessment, "phone_qr": qr_svg(phone_url, 90),
        "stage": {
            "data": reverse("scan_stage_data", args=[session.token]),
            "question_max": session.question_max, "max_score": float(session.assessment.max_score),
            "confident": CONFIDENT,
            "strings": {
                "check": _("check"), "total_differs": _("written total differs"),
                "seconds": _("%(n)s seconds"), "no_evidence": _("no score yet"),
                "one": _("sheet read"), "many": _("sheets read"),
            },
        },
    })


@login_required
def scan_stage_data(request, token):
    """What changed since `?seen=`, with the exam and outcome figures of all sheets.

    The answer names every student still in the table, so a row removed with
    "read again" also leaves the stage. The crops are the heavy part and go
    out once per sheet.
    """
    session = _instructor_session(request, token)
    sheets = list(session.sheets.order_by("updated_at"))
    seal = f"{len(sheets)}:{sheets[-1].updated_at.isoformat()}" if sheets else "0:"
    seen = request.GET.get("seen", "")
    if seen == seal:
        return JsonResponse({"seal": seal})
    has = set(request.GET.get("has", "").split(",")) if seen else set()
    names = {e.student.username: e.student.get_full_name()
             for e in session.assessment.offering.enrollments.select_related("student")}
    return JsonResponse({
        "seal": seal,
        "sheets": [{
            "id": sheet.pk, "version": sheet.updated_at.isoformat(),
            "name": names.get(sheet.student_number) or sheet.student_number,
            "scores": sheet.scores, "sum": sheet_sum(sheet), "total": sheet.written_total,
            "sure": [c >= CONFIDENT or i in sheet.edited for i, c in enumerate(sheet.confidence)],
            "crops": None if str(sheet.pk) in has else sheet.crops,
        } for sheet in sheets],
        "questions": questions(session, sheets), **forecast(session, sheets),
    })


@login_required
@require_POST
def scan_reread(request, token):
    """Remove a student's row so the phone reads the sheet again: {student}."""
    session = _instructor_session(request, token)
    try:
        number = str(json.loads(request.body)["student"])
    except (KeyError, TypeError, ValueError):
        return HttpResponseBadRequest("bad row")
    session.sheets.filter(student_number=number).delete()
    return JsonResponse({"ok": True})


@login_required
@require_POST
def scan_edit(request, token):
    """The instructor types a cell: {student, question, value}; value None empties it."""
    session = _instructor_session(request, token)
    try:
        data = json.loads(request.body)
        number, index = str(data["student"]), int(data["question"])
        value = None if data["value"] in (None, "") else _whole(data["value"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return HttpResponseBadRequest("bad edit")
    if not 0 <= index < len(session.question_max) or (value is not None and not 0 <= value <= MAX_POINTS):
        return HttpResponseBadRequest("bad edit")
    with transaction.atomic():
        # Locked: two cells of one row corrected on two computers must both stay.
        sheet = session.sheets.select_for_update().filter(student_number=number).first()
        if sheet is None:
            return HttpResponseBadRequest("bad edit")
        sheet.scores[index] = value
        sheet.edited = sorted(set(sheet.edited) | {index})
        if value is None or value > session.question_max[index]:  # no longer the paper that was approved
            sheet.edited = [i for i in sheet.edited if i < len(session.question_max)]
        sheet.save(update_fields=["scores", "edited", "updated_at"])
    return JsonResponse({"ok": True})


@login_required
@require_POST
def scan_approve(request, token):
    """The instructor has compared a row with the paper: {student, approved}. The place after the last question in `edited` says so."""
    session = _instructor_session(request, token)
    try:
        data = json.loads(request.body)
        number, approved = str(data["student"]), bool(data["approved"])
    except (KeyError, TypeError, ValueError):
        return HttpResponseBadRequest("bad row")
    n = len(session.question_max)
    with transaction.atomic():
        sheet = session.sheets.select_for_update().filter(student_number=number).first()
        if sheet is None:
            return HttpResponseBadRequest("bad row")
        if approved and any(s is None or s > most for s, most in zip(sheet.scores, session.question_max, strict=True)):
            return JsonResponse({"problem": _("A mark is missing or above the points of its question. Correct it first.")}, status=409)
        sheet.edited = list(range(n + 1)) if approved else []
        sheet.save(update_fields=["edited", "updated_at"])
    return JsonResponse({"ok": True})


@login_required
@require_POST
def scan_who(request, token):
    """The instructor corrects whose paper it is: {student, number, name}. Without a number the paper goes by its name."""
    session = _instructor_session(request, token)
    if not session.covers:  # printed sheets carry the number in their code
        raise Http404
    try:
        data = json.loads(request.body)
        old, number, name = str(data["student"]), "".join(str(data["number"]).split())[:150], " ".join(str(data["name"]).split())[:150]
    except (KeyError, TypeError, ValueError):
        return HttpResponseBadRequest("bad row")
    with transaction.atomic():
        ScanSession.objects.select_for_update().get(pk=session.pk)  # two rows must not take one number at the same moment
        sheet = session.sheets.filter(student_number=old).first()
        if sheet is None:
            return HttpResponseBadRequest("bad row")
        new = number or name or (old if not sheet.name and " " in old else _next_paper(session))
        if new != old and session.sheets.filter(student_number=new).exists():
            return JsonResponse({"problem": _("%(who)s is already in the table.") % {"who": new}}, status=409)
        sheet.student_number, sheet.name = new, name
        sheet.save(update_fields=["student_number", "name", "updated_at"])
    row = next(r for r in _rows(session) if r["student"] == new)
    return JsonResponse({"ok": True, **{key: row[key] for key in ("student", "number", "name", "in_class")}})


def _plain(text):
    """A name that starts like a formula stays a name when the file is opened in Excel."""
    return f"'{text}" if text[:1] in tuple("=+-@\t\r") else text


@login_required
def scan_export(request, token):
    """The table for Excel: semicolons and a byte order mark, so a Turkish Excel opens it as is."""
    session = _instructor_session(request, token)
    if session.covers:
        return _workbook(session.assessment, session)
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    n = len(session.question_max)
    writer.writerow(["student_number", "name", *[f"Q{i + 1} /{m}" for i, m in enumerate(session.question_max)],
                     "sum", "written_total", "check"])
    for row in sorted(_rows(session), key=lambda r: r["student"]):
        total = sum(s or 0 for s in row["scores"])
        low = [i for i in range(n) if row["confidence"][i] < CONFIDENT and i not in row["edited"]]
        notes = []
        if row["total"] is not None and row["total"] != total:
            notes.append("written total differs")
        if low:
            notes.append("check " + ", ".join(f"Q{i + 1}" for i in low))
        writer.writerow([_plain(row["student"]), _plain(row["name"]), *["" if s is None else s for s in row["scores"]],
                         total, "" if row["total"] is None else _whole(row["total"]), "; ".join(notes)])
    response = HttpResponse("\ufeff" + out.getvalue(), content_type="text/csv; charset=utf-8")
    name = f"{session.assessment.offering.course.code}_{session.assessment.name}_scan.csv".replace(" ", "_")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _workbook(exam, session=None):
    response = HttpResponse(workbook.build(exam, session), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = content_disposition_header(True, f"{exam.offering.course.code}_{exam.name}.xlsx".replace(" ", "_"))
    return response


@login_required
@require_POST
def exam_levels(request, assessment_id):
    """The instructor's LO and PO file for an exam. First what it says; with "sure" the scores follow it."""
    exam = _instructor_assessment(request, assessment_id)
    sent, wrong = _sent(request)
    if wrong:
        return wrong
    if sent[1] != ".xlsx":
        return JsonResponse({"problem": _("Bring it as an Excel file, .xlsx. From Google Sheets: File, Download, Microsoft Excel.")}, status=400)
    try:
        if "sure" in request.POST:
            found = marksheet.put_levels(exam, sent[2], sent[0])
            return JsonResponse({"ok": True, "source": ["file", sent[0]], "los": found["los"]})
        found = marksheet.levels_in(exam, sent[2])
    except marksheet.Refused as why:
        return JsonResponse({"problem": str(why)}, status=422)
    return JsonResponse({**found, "matrix": {po: {lo: found["matrix"].get((po, lo), 0) for lo in found["codes"]} for po in found["pos"]}, "file": sent[0]})


@login_required
def exam_levels_form(request, assessment_id):
    """The file to fill in for exam_levels."""
    exam = _instructor_assessment(request, assessment_id)
    response = HttpResponse(marksheet.levels_form(exam), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = content_disposition_header(True, f"{exam.offering.course.code}_{exam.name}_LO_PO.xlsx".replace(" ", "_"))
    return response


@login_required
def exam_workbook(request, assessment_id):
    """The exam's workbook with its newest papers."""
    return _workbook(_instructor_assessment(request, assessment_id))


def total_points(scores):
    return Decimal(sum(s or 0 for s in scores))
