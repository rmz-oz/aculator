"""The calendar page's own requests: ask, change a day, upload, read and delete a file (board.py, agent.py).

Every change answers with the new board, so the page draws what the database says.
"""

import json
import zipfile
from io import BytesIO
from pathlib import PurePath

from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from . import agent, class_list, course_setup, plan, support
from .access import HEAD, INSTRUCTOR, STUDENT, grade_entry_offerings, report_offerings, role_of, visible_offerings
from .board import board
from .course_syllabus import advice, editable, syllabus
from .department import write_action
from .gradebook import workbook
from .models import CourseFile, PlanItem, ProgramOutcome, Term

LARGEST = 10 * 1024 * 1024
OFFICE = "application/vnd.openxmlformats-officedocument."
TYPES = {
    ".pdf": "application/pdf", ".docx": f"{OFFICE}wordprocessingml.document", ".pptx": f"{OFFICE}presentationml.presentation",
    ".xlsx": f"{OFFICE}spreadsheetml.sheet", ".ipynb": "application/x-ipynb+json", ".csv": "text/csv", ".txt": "text/plain",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".zip": "application/zip",
}
STARTS = {".pdf": b"%PDF-", ".png": b"\x89PNG", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}


def _new_board(request, **more):
    return JsonResponse({"board": board(request.user), **more})


def _problem(text, status=400):
    return JsonResponse({"problem": text}, status=status)


@login_required
@require_POST
def calendar_ask(request):
    """A question or a wish. {} when Claude cannot answer; the page then says what is waiting."""
    question = request.POST.get("question", "").strip()[:500]
    if not question or role_of(request.user) is None:
        raise Http404
    at = request.POST.get("at", "")
    on_it, papers = support.on_page(at, request.user)
    return JsonResponse(agent.talk(question, _history(request), request.user, page=support.where(at, request.user), on_it=on_it, papers=papers) or {})


def _history(request):
    try:
        return [[str(q), str(a)] for q, a in json.loads(request.POST.get("history", "[]"))][-4:]
    except (ValueError, TypeError):
        return []


@login_required
@require_POST
def calendar_look(request):
    """A question about a photo or a PDF; the head may also ask without one. The file is not kept."""
    role, sent = role_of(request.user), request.FILES.get("file")
    if role is None or (sent is None and role != HEAD):
        raise Http404
    data, kind = None, ""
    if sent:
        if sent.size > LARGEST:
            return _problem(_("The file is larger than 10 MB."))
        ending, data = PurePath(sent.name).suffix.lower(), sent.read()
        if ending not in STARTS or not data.startswith(STARTS[ending]):
            return _problem(_("We can read a photo or a PDF."))
        kind = TYPES[ending]
    return JsonResponse(agent.look(request.user, request.POST.get("question", "").strip()[:500], request.POST.get("wish", ""), data, kind, _history(request)) or {})


@login_required
@require_POST
def calendar_change(request):
    """Do what one of the assistant's buttons says."""
    try:
        change = signing.loads(request.POST.get("token", ""), salt=agent.SALT, max_age=3600)
    except signing.BadSignature:
        return _problem(_("This button is an hour old. Ask again."))
    if change["user"] != request.user.pk:
        raise Http404
    taught = grade_entry_offerings(request.user)
    if change["do"] == "action":
        if role_of(request.user) != HEAD:
            raise Http404
        write_action(request.user, get_object_or_404(ProgramOutcome, pk=change["id"]), change["text"])
    elif change["do"] == "add":
        offering = get_object_or_404(taught, pk=change["course"])
        PlanItem.objects.get_or_create(offering=offering, kind=change["kind"], date=change["date"], title=change["title"],
                                       defaults={"title_tr": change["title_tr"]})
    elif change["do"] == "move":
        _move(get_object_or_404(PlanItem, pk=change["id"], offering__in=taught), agent._date(change["date"]))
    elif change["do"] == "remove":
        get_object_or_404(PlanItem, pk=change["id"], offering__in=taught).delete()
    elif change["do"] == "remove_file":
        get_object_or_404(CourseFile.objects.defer("data"), pk=change["id"], offering__in=taught).delete()
    return _new_board(request)


def _move(item, day):
    if item.given_on and item.given_on > day:
        item.given_on = None
    item.date = day
    item.save(update_fields=["date", "given_on"])


@login_required
@require_POST
def calendar_add(request):
    """The small form under a day."""
    offering = get_object_or_404(grade_entry_offerings(request.user).select_related("term"), pk=_id(request.POST.get("course")))
    day, title = agent._date(request.POST.get("date")), " ".join(request.POST.get("title", "").split())[:200]
    if request.POST.get("kind") not in agent.KINDS or not agent.in_term(day, offering.term, timezone.localdate()):
        return _problem(_("Choose a day of this term."))
    if not title:
        return _problem(_("Write what it is."))
    PlanItem.objects.create(offering=offering, kind=request.POST["kind"], date=day, title=title)
    return _new_board(request)


@login_required
@require_POST
def calendar_item(request, item_id):
    """Move or delete one day."""
    item = get_object_or_404(PlanItem.objects.select_related("offering__term"), pk=item_id, offering__in=grade_entry_offerings(request.user))
    if "delete" in request.POST:
        item.delete()
        return _new_board(request)
    day = agent._date(request.POST.get("date"))
    if not agent.in_term(day, item.offering.term, timezone.localdate()):
        return _problem(_("Choose a day of this term."))
    _move(item, day)
    return _new_board(request)


@login_required
@require_POST
def picture(request):
    """An iPhone photo (HEIC) as a JPEG, for browsers that cannot open one. Nothing is kept."""
    if role_of(request.user) is None:
        raise Http404
    sent = request.FILES.get("file")
    if sent is None or sent.size > LARGEST:
        return _problem(_("The file is larger than 10 MB.") if sent else _("Choose a file."))
    import pillow_heif  # only for these photos
    from PIL import Image, ImageOps

    try:
        found = pillow_heif.open_heif(sent.read(), convert_hdr_to_8bit=True)
        if found.size[0] * found.size[1] > 60_000_000:
            raise ValueError("too many pixels")
        photo = ImageOps.exif_transpose(found.to_pillow()).convert("RGB")
    except (ValueError, OSError, RuntimeError, EOFError, SyntaxError):
        return _problem(_("The file could not be opened. Is it damaged?"))
    photo.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
    out = BytesIO()
    photo.save(out, "JPEG", quality=88)
    return HttpResponse(out.getvalue(), content_type="image/jpeg")


def _id(text):
    return int(text) if text and text.isdigit() and len(text) < 15 else 0


def _looks_right(ending, data):
    if ending in STARTS:
        return data.startswith(STARTS[ending])
    if ending in (".docx", ".pptx", ".xlsx", ".zip"):
        return zipfile.is_zipfile(BytesIO(data))
    return b"\x00" not in data[:4096]


def _sent(request):
    """((name, ending, data), None) of the file in a request, or (None, the answer that says what is wrong with it)."""
    sent = request.FILES.get("file")
    if sent is None:
        return None, _problem(_("Choose a file."))
    name = PurePath(sent.name).name[-150:]
    ending = PurePath(name).suffix.lower()
    if ending == ".numbers":
        return None, _problem(_("Bring the form as an Excel file, .xlsx. From Numbers: File, Export To, Excel."))
    if ending not in TYPES:
        return None, _problem(_("This kind of file cannot be uploaded. PDF, Word, PowerPoint, Excel, notebook, picture and zip files can."))
    if sent.size > LARGEST:
        return None, _problem(_("The file is larger than 10 MB."))
    data = sent.read()
    if not data or not _looks_right(ending, data):
        return None, _problem(_("The file could not be opened. Is it damaged?"))
    return (name, ending, data), None


def _teacher_or_404(user):
    if role_of(user) not in (INSTRUCTOR, HEAD):
        raise Http404


@login_required
@require_POST
def file_recognise(request):
    """What a dropped file is and where it belongs. Nothing is kept; the page asks before anything happens."""
    _teacher_or_404(request.user)
    sent, wrong = _sent(request)
    if wrong:
        return wrong
    name, ending, data = sent
    found = course_setup.recognise(name, data, TYPES[ending], request.user)
    here = plan.current_offerings(request.user)
    taught = set(grade_entry_offerings(request.user).values_list("pk", flat=True))
    own = {o.course.code: o for o in here if o.pk in taught}
    offering, code = own.get(found["code"]), found["code"]
    answer = {"kind": found["kind"], "course": offering.pk if offering else 0, "code": course_setup._spaced(code) if code else "", "title": found["title"], "taken": ""}
    if found["kind"] == "mark_sheet":
        answer["exams"] = found["exams"]
    elif found["kind"] == "class_list":
        answer["students"] = len(found["rows"])
        answer["refused"] = class_list.refused(found["rows"])
        answer["classes"] = [{"id": o.pk, "code": course_setup._spaced(c), **{k: len(v) if k == "new" else v for k, v in class_list.compare(o, found["rows"]).items()}} for c, o in own.items()]
    elif code and not offering and here:
        answer["taken"] = course_setup.taken(code, here[0].term, request.user)
    return JsonResponse(answer)


@login_required
@require_POST
def course_read(request):
    """Read a syllabus as a new course: what would be set up, and the signed proposal."""
    _teacher_or_404(request.user)
    sent, wrong = _sent(request)
    if wrong:
        return wrong
    if sent[1] not in STARTS:
        return _problem(_("Upload the syllabus as a PDF or a picture, so that it can be read."))
    new, problem = course_setup.read_course(sent[2], TYPES[sent[1]], request.user, timezone.localdate())
    if not new:
        return _problem(problem, 422)
    term = Term(year=new["year"], season=new["season"])
    if problem := course_setup.taken(new["code"], Term.objects.filter(year=term.year, season=term.season).first(), request.user):
        return _problem(problem, 409)
    return JsonResponse({
        **{key: new[key] for key in ("title", "ects", "old", "outcomes", "from_catalogue", "grading")}, "code": course_setup._spaced(new["code"]), "term": str(term),
        "weeks": sum(d["kind"] == "lecture" for d in new["days"]), "days": sum(d["kind"] != "lecture" for d in new["days"]),
        "token": course_setup.sign(request.user, new),
    })


@login_required
@require_POST
def course_new(request):
    """Set up the course the instructor has seen."""
    _teacher_or_404(request.user)
    sent, wrong = _sent(request)
    if wrong:
        return wrong
    offering, problem = course_setup.create(request.user, request.POST.get("token", ""), sent[0], TYPES[sent[1]], sent[2])
    if not offering:
        return _problem(problem, 409)
    now = plan.current_offerings(request.user).filter(pk=offering.pk).exists()
    return _new_board(request, course=offering.pk, now=now, term=str(offering.term), weights=reverse("assessment_weights", args=[offering.pk]), syllabus=reverse("course_syllabus", args=[offering.pk]))


@login_required
@require_POST
def class_add(request, offering_id):
    """Enroll the students of a class list. The list itself is not kept."""
    offering = get_object_or_404(plan.current_offerings(request.user).filter(pk__in=grade_entry_offerings(request.user).values("pk")), pk=offering_id)
    sent, wrong = _sent(request)
    if wrong:
        return wrong
    rows = class_list.read(sent[2], sent[1]) if sent[1] in (".xlsx", ".csv") else []
    if not rows:
        return _problem(_("No students were found. The list needs a column with the student numbers and one with the names."))
    if class_list.refused(rows):
        return _problem(_("This is a demonstration that anyone can open, so only made-up students can be added here."), 403)
    return _new_board(request, added=class_list.enroll(offering, rows))


@login_required
@require_GET
def course_syllabus(request, offering_id):
    """The syllabus of a course, for its students, its instructors and the head."""
    offering = get_object_or_404(visible_offerings(request.user).select_related("course", "term"), pk=offering_id)
    shown, edits = syllabus(offering), grade_entry_offerings(request.user).filter(pk=offering.pk).exists()
    return render(request, "grading/course_syllabus.html", {
        "nav": "calendar", "offering": offering, "code": course_setup._spaced(offering.course.code), "syllabus": shown, "back": reverse("home"),
        "can_upload": edits, **({"editable": editable(offering, shown), "advice": advice(offering)} if edits else {}),
    })


@login_required
@require_POST
def file_upload(request, offering_id):
    """Keep a file on a course the user teaches. The page asks for a syllabus to be read afterwards."""
    offering = get_object_or_404(grade_entry_offerings(request.user), pk=offering_id)
    kind = request.POST.get("kind")
    if kind not in agent.FILE_KINDS:
        return _problem(_("Choose a file."))
    sent, wrong = _sent(request)
    if wrong:
        return wrong
    name, ending, data = sent
    if kind == CourseFile.Kind.SYLLABUS and ending not in (".pdf", ".png", ".jpg", ".jpeg"):
        return _problem(_("Upload the syllabus as a PDF or a picture, so that it can be read."))
    if problem := course_setup.no_room(len(data)):
        return _problem(problem)
    file = CourseFile.objects.create(offering=offering, uploaded_by=request.user, kind=kind, name=name,
                                     content_type=TYPES[ending], size=len(data), data=data)
    return _new_board(request, file=file.pk)


@login_required
@require_POST
def file_read(request, file_id):
    """Read the days in a syllabus. They are shown first; file_days puts them on the calendar."""
    file = get_object_or_404(CourseFile.objects.select_related("offering__course", "offering__term"),
                             pk=file_id, kind=CourseFile.Kind.SYLLABUS, offering__in=grade_entry_offerings(request.user))
    days = agent.read_syllabus(bytes(file.data), file.offering, request.user, content_type=file.content_type)
    if days is None:
        return _problem(_("The file is saved, but it could not be read now. Try again in a minute."), 503)
    if not days:
        return _problem(_("No days were found in this file. It is saved; you can add the days yourself."), 422)
    CourseFile.objects.filter(pk=file.pk).update(found=days)
    return JsonResponse({"days": days, "file": file.pk, "course": file.offering_id})


@login_required
@require_POST
def file_days(request, file_id):
    """Put the chosen days of a syllabus on the calendar. A day already there is not added again."""
    with transaction.atomic():
        file = get_object_or_404(CourseFile.objects.select_for_update().defer("data"), pk=file_id, offering__in=grade_entry_offerings(request.user))
        chosen = {_id(i) for i in request.POST.getlist("day") if i.isdigit()}
        there = {(item.kind, item.date.isoformat(), item.title) for item in file.offering.plan.all()}
        PlanItem.objects.bulk_create(
            PlanItem(offering=file.offering, source=file, kind=d["kind"], week=d["week"], date=d["date"],
                     given_on=d["given"] or None, title=d["title"], title_tr=d["title_tr"])
            for index, d in enumerate(file.found) if index in chosen and (d["kind"], d["date"], d["title"]) not in there
        )
    return _new_board(request)


@login_required
@require_POST
def file_delete(request, file_id):
    """Delete a file, and with a syllabus the days that came from it."""
    get_object_or_404(CourseFile.objects.defer("data"), pk=file_id, offering__in=grade_entry_offerings(request.user)).delete()
    return _new_board(request)


@login_required
@require_GET
def course_file(request, file_id):
    """Open a file. Students see the files of their courses, except the solutions."""
    files = CourseFile.objects.filter(offering__in=visible_offerings(request.user))
    if role_of(request.user) == STUDENT:
        files = files.exclude(kind=CourseFile.Kind.SOLUTION)
    file = get_object_or_404(files, pk=file_id)
    response = HttpResponse(bytes(file.data), content_type=file.content_type)
    # Only a PDF opens in the browser, and without scripts; everything else is saved.
    response["Content-Disposition"] = content_disposition_header(file.content_type != "application/pdf", file.name)
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; object-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'"
    return response


@login_required
@require_GET
def gradebook(request, offering_id):
    """The course's mark sheet as Excel, LO and PO results on its second sheet (gradebook.py)."""
    offering = get_object_or_404(report_offerings(request.user).select_related("course", "term"), pk=offering_id)
    response = HttpResponse(workbook(offering), content_type=TYPES[".xlsx"])
    name = f"{offering.course.code}_{offering.term.year}_{offering.term.season}.xlsx"
    response["Content-Disposition"] = content_disposition_header(True, name)
    return response
