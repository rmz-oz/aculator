"""A message to the people who make aculator: Ada drafts it (agent.py), the person changes it and sends it, or not."""

import logging

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.http import Http404, JsonResponse
from django.urls import Resolver404, resolve
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import cover, marksheet
from .access import grade_entry_offerings, role_of, visible_offerings
from .models import Assessment, ScanSession

logger = logging.getLogger(__name__)

PER_PERSON, PER_DAY = 5, 60  # an hour, and all together
MOST_PAPERS = 120  # of one exam, for Ada
# What the person has in front of them, for Ada. A page that is not here is only called by its name.
PAGES = {
    "home": "the first page: the calendar, or with the skills view the outcome scores",
    "course_syllabus": "the syllabus of {course}: weeks, grading, outcomes and books; its instructor edits each part with the pencil beside it",
    "course_report": "the class report of {course}: scores of the class for every outcome, exams, makeup exams, import of marks",
    "mudek": "the MÜDEK page: what is ready for the accreditation visit and what is missing, the evaluator's questions, MÜDEK's newest rules beside the department's numbers, the courses behind each outcome, and messages to instructors",
    "mark_sheet": "the mark sheet of {course}: marks question by question, levels of the questions, Excel form, papers from the phone",
    "assessment_weights": "the page that says which exam of {course} measures which learning outcome",
    "syllabus_import": "the page that brings the learning outcomes of {course} from the university's catalogue",
    "grade_import": "the page to paste or upload the marks of an exam of {course}",
    "scan_start": "the page that connects a phone to read the papers of an exam of {course}",
    "scan_board": "the page where the papers of an exam of {course} arrive from the phone",
    "scan_sheets": "the page with the papers read from the phone in {course}",
    "student_profile": "the outcome scores of one student",
    "po_detail": "the page that shows how one outcome score was computed, grade by grade",
}


def where(path, user):
    """Which page is at this address, in a sentence, or "" for an address that is not ours."""
    try:
        found = resolve(path.split("?")[0][:200])
    except Resolver404:
        return ""
    text = PAGES.get(found.url_name, "")
    if "{course}" not in text:
        return text
    offering = found.kwargs.get("offering_id")
    if exam := found.kwargs.get("assessment_id"):
        offering = Assessment.objects.filter(pk=exam).values_list("offering_id", flat=True).first()
    elif token := found.kwargs.get("token"):
        offering = ScanSession.objects.filter(token=token).values_list("assessment__offering_id", flat=True).first()
    course = visible_offerings(user).filter(pk=offering).values_list("course__code", flat=True).first()
    return text.format(course=course or "a course")


def on_page(path, user):
    """(what the page with papers or marks shows, {"PAPER_1": (number, name)}), for Ada. Names and numbers stay here."""
    try:
        found = resolve(path.split("?")[0][:200])
    except Resolver404:
        return None, {}
    taught, papers = grade_entry_offerings(user), {}
    if found.url_name == "scan_board":
        session = ScanSession.objects.filter(token=found.kwargs["token"], assessment__offering__in=taught).select_related("assessment").first()
        if session is None or not session.question_max:
            return None, {}
        asked = session.assessment.questions
        same = [q["max"] for q in asked] == session.question_max
        questions = [{"name": label, "max": most, "topic": asked[i]["topic"] if same else "", "los": asked[i]["los"] if same else {}} for i, (label, most) in enumerate(session.columns)]
        names = dict(session.assessment.offering.enrollments.values_list("student__username", "student__first_name"))
        rows = []
        for paper in session.sheets.order_by("-pk")[:MOST_PAPERS]:
            unsure = [i for i, sure in enumerate(paper.confidence[:len(questions)]) if sure < cover.SURE and i not in paper.edited]
            name = names.get(paper.student_number) or paper.name
            rows.append({"number": "" if paper.student_number == name else paper.student_number, "name": name, "scores": paper.scores, "unsure": unsure, "written_total": paper.written_total})
        kind, file = marksheet.level_source(session.assessment)
        said = {"file": f"the instructor's file {file}", "typed": "typed on the mark sheet", "none": "nowhere yet: every LO of the exam gets the exam's total; a file can be added with the button 'Upload the LO and PO file' on this page"}[kind]
        return {"exam": session.assessment.name, "levels_come_from": said, **_papers(questions, rows, papers)}, papers
    if found.url_name == "mark_sheet":
        offering = taught.filter(pk=found.kwargs["offering_id"]).first()
        if offering is None:
            return None, {}
        exams = [{"exam": e["name"], "percent_of_course": e["percent"], "day": e["held"],
                  **_papers(e["questions"], [row for row in e["rows"] if any(s is not None for s in row["scores"])][:MOST_PAPERS], papers)} for e in marksheet.state(offering)["exams"]]
        return {"exams": exams}, papers
    return None, {}


def _papers(questions, rows, papers):
    """The questions with their means in points, every paper's marks, and the cells to look at with the reason."""
    out, check = [], []
    for row in rows:
        alias = f"PAPER_{len(papers) + 1}"
        papers[alias] = (row["number"], row["name"])
        marks = dict(zip((q["name"] for q in questions), row["scores"], strict=False))
        paper = {"paper": alias, "marks": marks, "sum": round(sum(s or 0 for s in row["scores"]), 2)}
        if row.get("written_total") is not None:
            paper["total_written_on_it"] = row["written_total"]
            if row["written_total"] != paper["sum"]:
                check.append({"paper": alias, "why": "the total written on the paper is not the sum of its marks"})
        out.append(paper)
        for i, question in enumerate(questions):
            mark = row["scores"][i]
            why = "empty, no mark was read" if mark is None else "above the maximum" if mark > question["max"] else "the phone was not sure" if i in row["unsure"] else ""
            if why:
                check.append({"paper": alias, "question": question["name"], "mark": mark, "max": question["max"], "why": why})
    means = []
    for i, question in enumerate(questions):
        fair = [row["scores"][i] for row in rows if row["scores"][i] is not None and row["scores"][i] <= question["max"]]
        means.append({"question": question["name"], "topic": question["topic"], "max": question["max"], "mean": round(sum(fair) / len(fair), 1) if fair else None,
                      "measures_with_level_0_to_5": question["los"]})
    return {"questions": means, "papers": out, "to_check": check}


def _too_many(user):
    for key, limit, seconds in ((f"mail-{user.pk}", PER_PERSON, 3600), ("mail-all", PER_DAY, 86400)):
        cache.add(key, 0, seconds)
        try:
            if cache.incr(key) > limit:
                return True
        except ValueError:  # it ran out in between
            return True
    return False


@login_required
@require_POST
def message(request):
    """Send what the person wrote. Only they press the button; Ada never sends anything."""
    role = role_of(request.user)
    if role is None or not settings.SUPPORT_EMAIL:
        raise Http404
    subject = " ".join(request.POST.get("subject", "").split())[:120]
    body = request.POST.get("body", "").strip()[:3000]
    if not body:
        return JsonResponse({"problem": _("Write what you want to say.")}, status=400)
    if _too_many(request.user):
        return JsonResponse({"problem": _("That is many messages in an hour. Try again later.")}, status=429)
    user = request.user
    lines = [body, "", "--", f"{user.get_full_name() or user.username}, {role}", f"{timezone.localtime():%d.%m.%Y %H:%M}"]
    path = request.POST.get("at", "")[:200]
    if path.startswith("/") and "\n" not in path:
        lines.append(path)
    mail = EmailMessage(f"aculator: {subject or _('A message')}", "\n".join(lines), to=[settings.SUPPORT_EMAIL], reply_to=[user.email] if user.email else None)
    try:
        mail.send()
    except (OSError, ValueError) as error:  # SMTPException and URLError are OSErrors
        logger.warning("A message could not be sent: %s", type(error).__name__)
        return JsonResponse({"problem": _("It could not be sent. Your text is still here, try again in a moment.")}, status=502)
    return JsonResponse({"ok": True})
