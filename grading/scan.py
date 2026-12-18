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
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .access import grade_entry_offerings
from .models import Assessment, ScanSession, ScanSheet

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
def scan_board(request, token):
    session = _instructor_session(request, token)
    phone_url = request.build_absolute_uri(reverse("scan_phone", args=[session.token]))
    return render(request, "grading/scan_board.html", {
        "session": session, "assessment": session.assessment, "phone_url": phone_url,
        "phone_qr": qr_svg(phone_url, 44), "expires": session.created_at + SESSION_LIFE,
        "board": {
            "rows": reverse("scan_rows", args=[session.token]),
            "edit": reverse("scan_edit", args=[session.token]),
            "reread": reverse("scan_reread", args=[session.token]),
            "import": reverse("grade_import", args=[session.assessment.pk]),
            "question_max": session.question_max,
            "max_score": float(session.assessment.max_score),
            "confident": CONFIDENT,
            "strings": {
                "check": _("check"), "empty": _("empty"), "over": _("over the maximum"),
                "total_differs": _("written total differs"), "waiting": _("Waiting for the first sheet."),
                "sheets": _("sheets read"), "to_check": _("cells to check"),
                "fix_first": _("Correct the cells over the maximum first. Rows:"),
                "reread": _("Read again"),
                "progress": _("%(read)s of %(enrolled)s students read."),
                "missing": _("Not read yet:"),
                "all_read": _("Every student is read."),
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
    n = len(session.question_max)
    return render(request, "grading/scan_phone.html", {
        "session": session, "assessment": session.assessment,
        "phone": {
            "post": reverse("scan_sheet_post", args=[session.token]),
            "model": static("grading/digits.json"),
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
                "two_sheets": _("I see more than one sheet. Show one at a time."),
                "kept": _("already in the table; to replace it, press Read again on the computer"), "photo_none": _("No cover sheet found in this photo."),
            },
        },
    })


@require_POST
def scan_sheet_post(request, token):
    """The phone sends one sheet: {student, scores, confidence, total, crops}."""
    session = _phone_session(token)
    try:
        data = json.loads(request.body)
        number = str(data["student"])
        n = len(session.question_max)
        scores = [None if s is None else int(s) for s in data["scores"]]
        confidence = [max(0.0, min(1.0, float(c))) for c in data["confidence"]]
        total = None if data.get("total") is None else int(data["total"])
        crops = [str(c)[:6000] for c in data.get("crops", [])][: n + 1]
    except (KeyError, TypeError, ValueError):
        return HttpResponseBadRequest("bad sheet")
    if len(scores) != n or len(confidence) != n + 1 or any(c and not c.startswith("data:image/png;base64,") for c in crops):
        return HttpResponseBadRequest("bad sheet")
    if any(s is not None and not 0 <= s <= MAX_POINTS for s in scores):
        return HttpResponseBadRequest("bad sheet")
    if not session.assessment.offering.enrollments.filter(student__username=number).exists():
        return JsonResponse({"error": "not_enrolled"}, status=404)
    # A sheet already in the table stays as read and corrected; the board's
    # "read again" button removes the row so the next read replaces it.
    _, created = ScanSheet.objects.get_or_create(
        session=session, student_number=number,
        defaults={"scores": scores, "confidence": confidence, "written_total": total, "crops": crops, "edited": []},
    )
    return JsonResponse({"ok": True, "already": not created})


def _rows(session):
    names = {e.student.username: e.student.get_full_name()
             for e in session.assessment.offering.enrollments.select_related("student")}
    out = []
    for sheet in session.sheets.order_by("-updated_at"):
        out.append({
            "student": sheet.student_number, "name": names.get(sheet.student_number, ""),
            "scores": sheet.scores, "confidence": sheet.confidence, "total": sheet.written_total,
            "crops": sheet.crops, "edited": sheet.edited,
        })
    return out


@login_required
def scan_rows(request, token):
    session = _instructor_session(request, token)
    numbers = list(session.assessment.offering.enrollments.order_by("student__username")
                   .values_list("student__username", flat=True))
    read = set(session.sheets.values_list("student_number", flat=True))
    return JsonResponse({"rows": _rows(session), "enrolled": len(numbers),
                         "missing": [n for n in numbers if n not in read]})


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
        sheet = session.sheets.get(student_number=str(data["student"]))
        index = int(data["question"])
        value = None if data["value"] in (None, "") else int(data["value"])
    except (KeyError, TypeError, ValueError, ScanSheet.DoesNotExist):
        return HttpResponseBadRequest("bad edit")
    if not 0 <= index < len(session.question_max) or (value is not None and not 0 <= value <= MAX_POINTS):
        return HttpResponseBadRequest("bad edit")
    sheet.scores[index] = value
    sheet.edited = sorted(set(sheet.edited) | {index})
    sheet.save(update_fields=["scores", "edited", "updated_at"])
    return JsonResponse({"ok": True})


@login_required
def scan_export(request, token):
    """The table for Excel: semicolons and a byte order mark, so a Turkish Excel opens it as is."""
    session = _instructor_session(request, token)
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
        writer.writerow([row["student"], row["name"], *["" if s is None else s for s in row["scores"]],
                         total, "" if row["total"] is None else row["total"], "; ".join(notes)])
    response = HttpResponse("\ufeff" + out.getvalue(), content_type="text/csv; charset=utf-8")
    name = f"{session.assessment.offering.course.code}_{session.assessment.name}_scan.csv".replace(" ", "_")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def total_points(scores):
    return Decimal(sum(s or 0 for s in scores))
