"""The mark sheet of a course on the page: exams with their questions, levels and marks, as the faculty's form has them.

Marks per question live where the phone puts them, in ScanSheet; the course grade (Grade) holds one total per student
and is written only when the instructor asks for it, because a changed grade may send the student an e-mail.
"""

import hashlib
import json
import re
from collections import defaultdict
from datetime import date

from django.conf import settings
from django.core import serializers
from django.db import transaction
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from . import cover, faculty
from .access import grade_entry_offerings
from .models import Assessment, AssessmentLOWeight, Grade, LOPOWeight, POComponent, ScanSession, ScanSheet
from .ring import _outcomes, outcome_texts
from .target import po_target

MOST_QUESTIONS, MOST_ROWS, MOST_POINTS, MOST_EXAMS = 40, 600, 1000, 20
FAKE = re.compile(r"(student|öğrenci|fake_student_|paper|kâğıt)\s?\d+", re.IGNORECASE)


class Refused(Exception):
    """What the page tells the instructor instead of saving."""


def _exams(offering):
    return sorted(offering.assessments.filter(replaces=None), key=lambda a: (a.held_on is None, str(a.held_on or ""), a.pk))


def _questions(exam):
    """The questions of the exam, or those of the first paper the phone read."""
    if exam.questions:
        return exam.questions
    session = exam.scan_sessions.exclude(question_max=[]).order_by("-created_at").first()
    return [{"name": label, "topic": "", "max": most, "los": {}} for label, most in session.columns] if session else []


def _in_order(name):
    """Student 2 before Student 10."""
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in re.split(r"(\d+)", name.casefold()) if part]


def _base(questions):
    return hashlib.sha256(json.dumps(questions, sort_keys=True).encode()).hexdigest()[:16]


def _papers(exam, n):
    """The newest sheet of every student with as many marks as the exam has questions, and how many sheets do not fit."""
    papers, apart = {}, 0
    for paper in ScanSheet.objects.filter(session__assessment=exam).order_by("updated_at").defer("crops"):
        if len(paper.scores) == n:
            papers[paper.student_number] = paper
        else:
            apart += 1
    return papers, apart


def state(offering, user=None):
    """Everything the page draws."""
    seats = {seat.student.username: seat for seat in offering.enrollments.select_related("student")}
    totals = defaultdict(dict)
    for grade in Grade.objects.filter(enrollment__offering=offering).select_related("assessment"):
        totals[grade.assessment_id][grade.enrollment_id] = grade
    weights = defaultdict(dict)
    los = list(offering.learning_outcomes.all())
    codes = {lo.pk: lo.code for lo in los}
    for w in AssessmentLOWeight.objects.filter(assessment__offering=offering):
        weights[w.assessment_id][codes[w.learning_outcome_id]] = float(w.weight)
    levels = defaultdict(list)
    for w in LOPOWeight.objects.filter(learning_outcome__offering=offering).select_related("component__program_outcome"):
        levels[w.component.program_outcome.code, codes[w.learning_outcome_id]].append(w.weight)
    pos = [{"code": code, "name": str(name)} for code, name in _outcomes()]
    today = timezone.now()
    exams, tabs = [], _exams(offering)
    for exam in tabs:
        questions = _questions(exam)
        papers, apart = _papers(exam, len(questions))
        rows = []
        for number in [*seats, *(n for n in papers if n not in seats)]:
            seat, paper = seats.get(number), papers.get(number)
            grade = totals[exam.pk].get(seat.pk) if seat else None
            name = seat.student.get_full_name() if seat else paper.name
            unsure = [i for i in range(len(questions)) if i not in paper.edited and i < len(paper.confidence) and paper.confidence[i] < cover.SURE] if paper else []
            rows.append({
                "id": paper.pk if paper else 0, "number": "" if number == name else number, "key": number, "name": name, "in_class": bool(seat),
                "scores": paper.scores if paper else [None] * len(questions), "absent": paper.absent if paper else bool(grade and grade.status == Grade.Status.ABSENT),
                "unsure": unsure, "total": round(float(grade.score / exam.max_score * 100), 2) if grade else None,
            })
        rows.sort(key=lambda row: _in_order(row["name"] or row["number"]))
        exams.append({
            "id": exam.pk, "name": exam.name, "percent": float(exam.percent) if exam.percent is not None else None, "held": exam.held_on.isoformat() if exam.held_on else "",
            "questions": questions, "base": _base(questions), "weights": weights[exam.pk], "rows": rows, "apart": apart,
            "live": exam.scan_sessions.filter(created_at__gt=today - timezone.timedelta(hours=24)).exists(), "graded": len(totals[exam.pk]),
            "scan": reverse("scan_start", args=[exam.pk]),
        })
    shown = {a.pk for a in tabs}
    earlier = Assessment.objects.none() if user is None else Assessment.objects.filter(
        offering__in=grade_entry_offerings(user), offering__course=offering.course_id).exclude(offering=offering).exclude(questions=[]).select_related("offering__term")
    return {
        "target": float(po_target()), "los": [{"code": lo.code, "text": lo.description} for lo in los], "pos": pos,
        "matrix": {po["code"]: {lo.code: round(sum(found) / len(found)) for lo in los if (found := levels.get((po["code"], lo.code)))} for po in pos},
        "exams": exams,
        "earlier": [{"name": f"{a.name}, {a.offering.term}", "questions": a.questions} for a in sorted(earlier, key=lambda a: (-a.offering.term.year, a.offering.term.season, a.name))[:6]],
        "other": [{"name": a.name, "weights": weights[a.pk], "totals": {seat.student.username: round(float(totals[a.pk][seat.pk].score / a.max_score * 100), 2) for seat in seats.values() if seat.pk in totals[a.pk]}}
                  for a in offering.assessments.filter(replaces=None) if a.pk not in shown and totals[a.pk]],
    }


# Saving

def _clean_questions(raw, los, old):
    """(questions, where each one was before)."""
    if not isinstance(raw, list) or len(raw) > MOST_QUESTIONS:
        raise Refused(_("An exam can have up to %(n)s questions.") % {"n": MOST_QUESTIONS})
    questions, origin, names = [], [], set()
    for item in raw:
        name, most, before = faculty.text(item.get("name"))[:40], faculty.number(item.get("max")), item.get("from")
        if not name:
            raise Refused(_("Every question needs a name."))
        if name.casefold() in names:
            raise Refused(_("Two questions are called %(name)s.") % {"name": name})
        if most is None or not 0 < most <= MOST_POINTS:
            raise Refused(_("How many points is %(name)s? Write a number above 0.") % {"name": name})
        names.add(name.casefold())
        levels = item.get("los") or {}
        kept = {lo: level for lo in los if (level := faculty._level(levels.get(lo)))}
        questions.append({"name": name, "topic": faculty.text(item.get("topic")), "max": most, "los": kept})
        origin.append(before if isinstance(before, int) and not isinstance(before, bool) and 0 <= before < old else None)
    return questions, origin


def _move(values, origin, empty):
    return [values[i] if i is not None and i < len(values) else empty for i in origin]


def _scores(raw, questions, who):
    if not isinstance(raw, list) or len(raw) != len(questions):
        raise Refused(_("The questions changed since this page was opened. Open it again."))
    scores = []
    for value, question in zip(raw, questions, strict=True):
        score = None if value in (None, "") else faculty.number(value)
        if value not in (None, "") and (score is None or not 0 <= score <= question["max"]):
            raise Refused(_("%(name)s, %(question)s: a mark is from 0 to %(max)s.") % {"name": who, "question": question["name"], "max": question["max"]})
        scores.append(score)
    return scores


def _session(exam, user, questions):
    """The session typed marks go to: one with the parts the exam has now."""
    names, most = [q["name"] for q in questions], [q["max"] for q in questions]
    for session in exam.scan_sessions.order_by("-created_at"):
        if session.question_max == most and session.labels == names:
            return session
    return ScanSession.objects.create(assessment=exam, created_by=user, question_max=most, parts=names, covers=True)


def _change_questions(exam, questions, origin):
    """Carry every mark with its question: a question put in or taken out must not move the marks beside it."""
    old = _questions(exam)
    for session in exam.scan_sessions.select_for_update():
        if len(session.question_max) != len(old):
            continue
        session.question_max, session.parts = [q["max"] for q in questions], [q["name"] for q in questions]
        session.save(update_fields=["question_max", "parts"])
        for paper in session.sheets.all():
            paper.edited = [i for i, before in enumerate(origin) if before in paper.edited]
            paper.confidence = [*_move(paper.confidence, origin, 1.0), *paper.confidence[len(old):len(old) + 1]]
            paper.crops = [*_move(paper.crops, origin, ""), *paper.crops[len(old):len(old) + 1]] if paper.crops else []
            paper.scores = _move(paper.scores, origin, None)
            paper.save(update_fields=["edited", "confidence", "crops", "scores"])
    for question, before in zip(questions, origin, strict=True):
        if before is not None and question["max"] < old[before]["max"]:
            index = questions.index(question)
            above = sum(1 for paper in _papers(exam, len(questions))[0].values() if paper.scores[index] is not None and paper.scores[index] > question["max"])
            if above:
                raise Refused(ngettext("%(n)s student has more than %(max)s points in %(name)s.", "%(n)s students have more than %(max)s points in %(name)s.", above)
                              % {"n": above, "max": question["max"], "name": question["name"]})


def _weigh(exam, los):
    """An exam nobody weighed yet counts in an LO by its share of the course and by the points that measure it."""
    there = set(exam.lo_weights.values_list("learning_outcome__code", flat=True))
    whole = sum(q["max"] for q in exam.questions) or 1
    share = float(exam.percent) / 100 if exam.percent else 1
    for lo in los:
        part = sum(q["max"] * q["los"].get(lo.code, 0) / 5 for q in exam.questions) / whole
        if part and lo.code not in there:
            AssessmentLOWeight.objects.create(assessment=exam, learning_outcome=lo, weight=str(max(0.0001, round(min(1, share * part), 4))))


def _name(offering, value, exam=None):
    name = faculty.text(value)[:100]
    if not name:
        raise Refused(_("The exam needs a name."))
    if offering.assessments.filter(name__iexact=name).exclude(pk=exam.pk if exam else None).exists():
        raise Refused(_("This course already has %(name)s.") % {"name": name})
    return name


@transaction.atomic
def save_exam(offering, user, data):
    """One change of one exam: its questions, and the students whose row changed."""
    exam = Assessment.objects.select_for_update().filter(offering=offering, pk=data.get("exam") if isinstance(data.get("exam"), int) else 0).first()
    if exam is None:
        raise Refused(_("This exam is not here any more. Open the page again."))
    los = list(offering.learning_outcomes.all())
    old = _questions(exam)
    if data.get("base") != _base(old):
        raise Refused(_("The questions changed since this page was opened. Open it again."))
    _refuse_stale(_papers(exam, len(old))[0], data.get("rows", []), len(old))
    if "name" in data:
        exam.name = _name(offering, data["name"], exam)
    if "percent" in data:
        share = None if data["percent"] in (None, "") else faculty.number(data["percent"])
        if data["percent"] not in (None, "") and (share is None or not 0 <= share <= 100):
            raise Refused(_("The share of the course is from 0 to 100."))
        exam.percent = share
    if "held" in data:
        try:
            exam.held_on = date.fromisoformat(data["held"]) if data["held"] else None
        except (TypeError, ValueError):
            raise Refused(_("That is not a date.")) from None
    questions = old
    if "questions" in data:
        questions, origin = _clean_questions(data["questions"], [lo.code for lo in los], len(old))
        _change_questions(exam, questions, origin)
        # The levels stay "from the file" until somebody types over one of them.
        before = [old[i] if i is not None else {} for i in origin]
        if any(q.get("file") for q in before) and all(q["los"] == {lo: n for lo, n in was.get("los", {}).items() if n} for q, was in zip(questions, before, strict=True)):
            questions = [{**q, "file": was.get("file", "")} for q, was in zip(questions, before, strict=True)]
    exam.questions = questions
    exam.save()
    _weigh(exam, los)
    gone = [i for i in data.get("gone", []) if isinstance(i, int)]
    if gone:
        keys = ScanSheet.objects.filter(session__assessment=exam, pk__in=gone).values_list("student_number", flat=True)
        ScanSheet.objects.filter(session__assessment=exam, student_number__in=list(keys)).delete()
    rows = data.get("rows", [])
    if rows and questions:
        _write_rows(exam, user, questions, rows)
    return exam


def _refuse_stale(papers, rows, n):
    """A row somebody else changed while the page was open is not written over: `seen` is what the page had shown."""
    for row in rows:
        seen, paper = row.get("seen"), papers.get(faculty.text(row.get("key")))
        if not isinstance(seen, list) or len(seen) != n:
            continue
        stored = paper.scores if paper else [None] * n
        if stored != seen and stored != row.get("scores") or paper and paper.absent and not (row.get("was_absent") or row.get("absent")):
            raise Refused(_("The marks of %(name)s were changed somewhere else after this page was opened. Open it again to see them.")
                          % {"name": faculty.text(row.get("name")) or faculty.text(row.get("key"))})


def _write_rows(exam, user, questions, rows):
    session = _session(exam, user, questions)
    if len(rows) > MOST_ROWS:
        raise Refused(_("That is too many students for one exam."))
    papers, _apart = _papers(exam, len(questions))
    seats = set(exam.offering.enrollments.values_list("student__username", flat=True))
    for row in rows:
        name, number = faculty.text(row.get("name")), faculty.text(row.get("number"))
        key, before = number or name, faculty.text(row.get("key"))
        if not key:
            raise Refused(_("A student needs a number or a name."))
        if key != before and (key in papers or key in seats):
            raise Refused(_("%(name)s is already in the list.") % {"name": key})
        absent = bool(row.get("absent"))
        scores = [None] * len(questions) if absent else _scores(row.get("scores"), questions, name or number)
        paper = papers.pop(before, None) if before else None
        if paper is None:
            paper = ScanSheet(session=session, confidence=[1.0] * (len(questions) + 1), scores=[None] * len(questions))
        paper.edited = sorted({i for i in range(len(questions)) if i in paper.edited or scores[i] != paper.scores[i] or i in (row.get("checked") or [])})
        paper.student_number, paper.name, paper.scores, paper.absent = key, name, scores, absent
        paper.save()
        papers[key] = paper


def add_exam(offering, name):
    if len(_exams(offering)) >= MOST_EXAMS:
        raise Refused(_("This course has enough exams."))
    return Assessment.objects.create(offering=offering, name=_name(offering, name), max_score=100)


@transaction.atomic
def delete_exam(offering, pk):
    """Only an exam without marks; what students were given is never removed with one press."""
    exam = offering.assessments.filter(pk=pk if isinstance(pk, int) else 0).first()
    if exam is None:
        return
    if exam.grades.exists() or ScanSheet.objects.filter(session__assessment=exam).exists():
        raise Refused(_("%(name)s has marks. Remove its students first.") % {"name": exam.name})
    exam.delete()


@transaction.atomic
def save_levels(offering, levels):
    """PO x LO levels that changed: {"PO3": {"LO1": 4}}; 0 takes the link away."""
    los = {lo.code: lo for lo in offering.learning_outcomes.all()}
    parts = defaultdict(list)
    for part in POComponent.objects.select_related("program_outcome"):
        parts[part.program_outcome.code].append(part)
    for po, row in levels.items() if isinstance(levels, dict) else ():
        for code, value in row.items() if isinstance(row, dict) else ():
            if code not in los or po not in parts:
                continue
            level = faculty._level(value)
            there = LOPOWeight.objects.filter(learning_outcome=los[code], component__in=parts[po])
            found = [w.weight for w in there]
            if (round(sum(found) / len(found)) if found else 0) == level:
                continue  # levels given per part of the PO stay as they are
            kept = {w.component_id for w in there}
            there.delete()
            for part in [p for p in parts[po] if not kept or p.pk in kept] if level else ():  # the parts the head chose stay
                LOPOWeight.objects.create(learning_outcome=los[code], component=part, weight=level)


@transaction.atomic
def to_grades(offering, pk):
    """Write the totals of the finished papers into the course marks of the students in the class. How many changed."""
    exam = offering.assessments.select_for_update().filter(pk=pk if isinstance(pk, int) else 0).first()
    if exam is None or not exam.questions:
        return 0
    whole, seats, changed = sum(q["max"] for q in exam.questions), {s.student.username: s for s in offering.enrollments.select_related("student")}, 0
    there = {g.enrollment_id: g for g in Grade.objects.filter(assessment=exam, enrollment__offering=offering)}
    for number, paper in _papers(exam, len(exam.questions))[0].items():
        seat = seats.get(number)
        if seat is None or not paper.absent and None in paper.scores:
            continue
        score = 0 if paper.absent else round(sum(paper.scores) / whole * float(exam.max_score), 2)
        status = Grade.Status.ABSENT if paper.absent else Grade.Status.GRADED
        grade = there.get(seat.pk) or Grade(enrollment=seat, assessment=exam)
        if grade.pk and float(grade.score) == score and grade.status == status:
            continue
        grade.score, grade.status = score, status
        grade.save()
        changed += 1
    return changed


# The levels: which question measures which LO, and how much each LO serves each PO

def level_source(exam):
    """Where the levels of the exam's questions come from: ("file", its name), ("typed", ""), or ("none", "") when it has none."""
    file = next((q["file"] for q in exam.questions if q.get("file")), "")
    return ("file", file) if file else ("typed", "") if any(q.get("los") for q in exam.questions) else ("none", "")


def flow(exam):
    """What scan_board.js draws the way from the questions to the POs with, or None when no question has a level."""
    if not any(q.get("los") for q in exam.questions):
        return None
    found = state(exam.offering)
    used = {lo for q in exam.questions for lo, level in q["los"].items() if level}
    matrix = {po: {lo: level for lo, level in row.items() if level and lo in used} for po, row in found["matrix"].items()}
    return {
        "columns": [[q["name"], q["max"]] for q in exam.questions],
        "levels": {q["name"]: q["los"] for q in exam.questions}, "matrix": {po: row for po, row in matrix.items() if row},
        "los": {lo["code"]: lo["text"] for lo in found["los"] if lo["code"] in used}, "pos": {po["code"]: po["name"] for po in found["pos"] if matrix.get(po["code"])},
    }


def levels_in(exam, data):
    """What an instructor's LO and PO file says about this exam, against what the course has. Nothing is saved."""
    offering, questions = exam.offering, exam.questions
    codes, pos = [lo.code for lo in offering.learning_outcomes.all()], [code for code, _name in _outcomes()]
    found = faculty.links(data, exam.name, [q["name"] for q in questions])
    if found["wrong"]:
        raise Refused(ngettext("%(n)s level in the file is not a whole number from 0 to 5.", "%(n)s levels in the file are not whole numbers from 0 to 5.", found["wrong"]) % {"n": found["wrong"]})
    if not found["los"]:
        raise Refused(_("I did not find a table of these questions and the LOs in the file. The file to fill in has the tables ready."))
    named = {lo for row in found["los"].values() for lo in row} | {lo for _po, lo in found["matrix"]}
    los = {q["name"]: {lo: level for lo, level in found["los"].get(faculty.key(q["name"]), {}).items() if lo in codes} for q in questions}
    if not any(los.values()):
        raise Refused(_("Every level in the file is 0. Give at least one question a level from 1 to 5."))
    matrix = {(po, lo): level for (po, lo), level in found["matrix"].items() if po in pos and lo in codes}
    had = defaultdict(list)
    for w in LOPOWeight.objects.filter(learning_outcome__offering=offering).select_related("component__program_outcome", "learning_outcome"):
        had[w.component.program_outcome.code, w.learning_outcome.code].append(w.weight)
    changed = [pair for pair, level in matrix.items() if level != (round(sum(had[pair]) / len(had[pair])) if had.get(pair) else 0)]
    return {
        "codes": codes, "los": los, "matrix": matrix, "pos": sorted({po for (po, _lo), level in matrix.items() if level}, key=pos.index), "changed": len(changed),
        "nothing": [name for name, row in los.items() if not row], "unknown": sorted(named - set(codes)), "other": found["other"],
    }


@transaction.atomic
def put_levels(exam, data, file):
    """Count this exam from now on as the file says. Its place in each LO is worked out again from the file's levels."""
    exam = Assessment.objects.select_for_update().get(pk=exam.pk)
    found = levels_in(exam, data)
    exam.questions = [{**q, "los": found["los"][q["name"]], "file": file[-100:]} for q in exam.questions]
    exam.save(update_fields=["questions"])
    exam.lo_weights.all().delete()
    _weigh(exam, list(exam.offering.learning_outcomes.all()))
    levels = defaultdict(dict)
    for (po, lo), level in found["matrix"].items():
        levels[po][lo] = level
    save_levels(exam.offering, levels)
    return found


def levels_form(exam):
    """The file to fill in: this exam's questions with the levels they have now, and nobody's name."""
    found = state(exam.offering)
    return faculty.write(
        exam.offering.course.code, exam.offering.course.name, [(lo["code"], lo["text"]) for lo in found["los"]] or [(f"LO{n}", "") for n in range(1, 6)],
        outcome_texts(), {(po, lo): level for po, row in found["matrix"].items() for lo, level in row.items()},
        [{"name": exam.name, "percent": float(exam.percent) if exam.percent is not None else None, "questions": exam.questions}])


# The workbook in and out

def form(offering, blank=False):
    """The workbook of the course's exams (faculty.py), with the class or without anybody in it."""
    from .board import HOMEWORK  # board.py leads back here

    found = state(offering)
    shown = [e for e in found["exams"] if e["questions"] or not HOMEWORK.search(e["name"])]  # homework without questions has no table in the form
    people, place = [], {}
    if not blank:
        for index, exam in enumerate(shown):
            for row in exam["rows"]:
                if row["key"] not in place:
                    place[row["key"]] = len(people)
                    people.append((row["number"], row["name"], {}))
                if row["absent"] or any(s is not None for s in row["scores"]):
                    people[place[row["key"]]][2][index] = "absent" if row["absent"] else row["scores"]
        people.sort(key=lambda who: _in_order(who[1] or who[0]))
    exams = shown or [{"name": _("Midterm"), "percent": None, "questions": []}]
    matrix = {(po, lo): level for po, row in found["matrix"].items() for lo, level in row.items()}
    return faculty.write(offering.course.code, offering.course.name, [(lo["code"], lo["text"]) for lo in found["los"]] or [(f"LO{n}", "") for n in range(1, 6)],
                         outcome_texts(), matrix, exams, people)


def _target(offering, name, taken):
    """The exam of the course a tab belongs to: the same name, else the only midterm or final."""
    exams = [e for e in _exams(offering) if e.pk not in taken]
    same = next((e for e in exams if faculty.key(e.name) == faculty.key(name)), None)
    if same:
        return same
    for words in (("midterm", "vize", "arasinav", "ararapor"), ("final",)):
        if any(w in faculty.key(name) for w in words):
            like = [e for e in exams if any(w in faculty.key(e.name) for w in words)]
            if len(like) == 1:
                return like[0]
    return None


def _seats(offering):
    """The usernames of the class, by number and by name."""
    seats = {}
    for seat in offering.enrollments.select_related("student"):
        seats[faculty.key(seat.student.get_full_name())] = seats[seat.student.username] = seat.student.username
    return seats


def _who(line, seats):
    return seats.get(line["number"]) or seats.get(faculty.key(line["name"])) or line["number"] or line["name"]


def _there(exam, questions):
    """The papers of the exam when it has these very questions, else None: marks of other questions cannot be compared."""
    def parts(rows):
        return [(faculty.key(q["name"]), float(q["max"])) for q in rows]
    return _papers(exam, len(questions))[0] if parts(_questions(exam)) == parts(questions) else None


def _over(found, there, seats):
    """Marks above the points of their question, without those the paper itself has already."""
    count = 0
    for line in found["students"]:
        paper = (there or {}).get(_who(line, seats))
        before = paper.scores if paper else [None] * len(line["scores"])
        count += sum(new is not None and new > q["max"] and new != old for new, old, q in zip(line["scores"], before, found["questions"], strict=True))
    return count


def _differs(line, paper):
    return line["absent"] != paper.absent or not line["absent"] and line["scores"] != paper.scores


def _beside(offering, data, seats, save=False):
    """How many students have something new beside the marks. A blank cell takes nothing away: the file may be an old one."""
    known = set(seats.values()) | set(ScanSheet.objects.filter(session__assessment__offering=offering).values_list("student_number", flat=True))
    works = {faculty.key(a.name): a for a in _exams(offering) if not _questions(a)}
    graded = set(Grade.objects.filter(assessment__in=works.values()).values_list("assessment_id", "enrollment__student__username"))
    kept, changed = json.loads(json.dumps(offering.beside)), 0
    for line in faculty.beside(data):
        who = _who(line, seats)
        if who not in known:
            continue
        before = kept.get(who, {})
        note = ", ".join(part for part in re.split(r",\s*", line.get("note", "")) if part and not re.search(r": (absent|girmedi)$", part))  # written by us
        now = {**before, **{kind: value for kind, value in (("attendance", line.get("attendance")), ("letter", line.get("letter", "")[:10]), ("note", note[:300])) if value not in (None, "")}}
        # A course mark is changed where the course marks are; here only work that has none.
        work = {str(a.pk): value for name, value in line["work"].items() if (a := works.get(faculty.key(name))) and (a.pk, who) not in graded}
        if work or "work" in before:
            now["work"] = {**before.get("work", {}), **work}
        if now != before:
            kept[who], changed = now, changed + 1
    if save and changed:
        offering.beside = kept
        offering.save(update_fields=["beside"])
    return changed


def beside(offering, data):
    return _beside(offering, data, _seats(offering))


def preview(offering, data):
    """What a filled-in form would do, before it does it."""
    exams, taken = [], set()
    codes, seats = {lo.code for lo in offering.learning_outcomes.all()}, _seats(offering)
    for found in faculty.read(data)[:MOST_EXAMS]:
        target = _target(offering, found["name"], taken)
        if target:
            taken.add(target.pk)
        filled = [s for s in found["students"] if s["absent"] or any(x is not None for x in s["scores"])]
        there = _there(target, found["questions"]) if target else None
        changed = ScanSheet.objects.filter(session__assessment=target).count() if there is None and target else sum(
            _differs(s, paper) for s in filled if (paper := (there or {}).get(_who(s, seats))))
        exams.append({
            "name": target.name if target else found["name"], "tab": found["name"], "new": target is None, "questions": len(found["questions"]), "students": len(found["students"]), "marked": len(filled),
            "over": _over(found, there, seats), "loose": [q["name"] for q in found["questions"] if not q["los"]], "had": changed,
            "unknown": sorted({lo for q in found["questions"] for lo in q["los"]} - codes),
        })
    return exams


def snapshot(offering):
    """The exams as they are, so that a form brought by mistake can be taken back."""
    exams = offering.assessments.all()
    return json.dumps(offering.beside) + "\n" + serializers.serialize("json", [
        *exams, *AssessmentLOWeight.objects.filter(assessment__in=exams), *LOPOWeight.objects.filter(learning_outcome__offering=offering),
        *ScanSession.objects.filter(assessment__in=exams), *ScanSheet.objects.filter(session__assessment__in=exams)])


@transaction.atomic
def restore(offering, kept):
    """Put a snapshot back. An exam the form made goes, unless it has got course marks since."""
    aside, kept = kept.split("\n", 1)
    offering.beside = json.loads(aside)
    offering.save(update_fields=["beside"])
    found = [item.object for item in serializers.deserialize("json", kept)]
    before = {item.pk for item in found if isinstance(item, Assessment)}
    LOPOWeight.objects.filter(learning_outcome__offering=offering).delete()
    ScanSession.objects.filter(assessment__offering=offering).delete()
    AssessmentLOWeight.objects.filter(assessment__offering=offering).delete()
    offering.assessments.exclude(pk__in=before).filter(grades=None).delete()
    there = set(offering.assessments.values_list("pk", flat=True))
    for item in found:
        if isinstance(item, Assessment) and item.pk not in there:
            continue
        item.save()


def hidden(name):
    """In the open demonstration nobody's real name comes in from a file."""
    return settings.DEMO and bool(name) and not FAKE.fullmatch(name)


def _correct(paper, line, questions):
    """Take over from a file what differs from the paper. Its pictures and the marks still to check stay."""
    paper.was = list(paper.scores)
    paper.absent = line["absent"]
    for i, (new, before) in enumerate(zip(line["scores"], paper.was, strict=True)):
        if line["absent"]:
            paper.scores[i] = None
        elif new != before:
            over = new is not None and new > questions[i]["max"]
            paper.scores[i] = None if over else new
            if over:
                paper.confidence[i] = 0.0
                paper.edited = [e for e in paper.edited if e != i]
            else:
                paper.edited = sorted({*paper.edited, i})
    if any(s is None for s in paper.scores):  # no longer the paper that was approved
        paper.edited = [e for e in paper.edited if e < len(questions)]
    paper.save(update_fields=["scores", "absent", "confidence", "edited", "updated_at"])


@transaction.atomic
def bring(offering, user, data, file=""):
    """Put a filled-in form into the course. Returns {"exams", "students", "over", "hidden"}."""
    done, taken = {"exams": 0, "students": 0, "over": 0, "hidden": 0, "first": 0}, set()
    los = list(offering.learning_outcomes.all())
    codes, seats = [lo.code for lo in los], _seats(offering)
    aliases = {}
    for index, found in enumerate(faculty.read(data)[:MOST_EXAMS]):
        exam = _target(offering, found["name"], taken) or Assessment.objects.create(offering=offering, name=_free(offering, found["name"]), max_score=100)
        taken.add(exam.pk)
        done["first"] = done["first"] or exam.pk
        if found["percent"] is not None and exam.percent is None:
            exam.percent = found["percent"]
        topics = {faculty.key(q["name"]): q.get("topic", "") for q in _questions(exam)}
        filled = [s for s in found["students"] if s["absent"] or any(x is not None for x in s["scores"])]
        questions = [{**q, "topic": q["topic"] or topics.get(faculty.key(q["name"]), ""), "los": {lo: level for lo, level in q["los"].items() if lo in codes}} for q in found["questions"]]
        if any(not q["los"] for q in questions):  # a form without levels keeps those the course has
            had = {faculty.key(q["name"]): q["los"] for q in _questions(exam)}
            questions = [{**q, "los": q["los"] or had.get(faculty.key(q["name"]), {})} for q in questions]
        elif file:
            questions = [{**q, "file": file[-100:]} for q in questions]
            exam.lo_weights.all().delete()  # worked out again from the levels of the file
        old = _questions(exam)
        there = _there(exam, questions)  # with the same questions, only what differs is written
        if filled and there is None:
            exam.scan_sessions.all().delete()  # the file has the marks now
        elif not filled:
            at = {faculty.key(q["name"]): i for i, q in enumerate(old)}
            _change_questions(exam, questions, [at.get(faculty.key(q["name"])) for q in questions])
        exam.questions = questions
        exam.save()
        _weigh(exam, los)
        if filled:
            session = None
            for s in filled:
                number, name = s["number"], s["name"]
                if paper := (there or {}).get(_who(s, seats)):
                    if _differs(s, paper):
                        _correct(paper, s, questions)
                        done["over"] += sum(x is not None and x > q["max"] and x != old_ for x, old_, q in zip(s["scores"], paper.was, questions, strict=True))
                    continue
                if hidden(name or number):
                    alias = aliases.setdefault(number or name, _("Student %(n)s") % {"n": len(aliases) + 1})
                    number, name = "", alias
                    done["hidden"] += 1
                who, session = _who({"number": number, "name": name}, seats), session or _session(exam, user, questions)
                over = [i for i, (x, q) in enumerate(zip(s["scores"], questions, strict=True)) if x is not None and x > q["max"]]
                done["over"] += len(over)
                ScanSheet.objects.update_or_create(session=session, student_number=who, defaults={
                    "name": name, "scores": [None if i in over else x for i, x in enumerate(s["scores"])], "absent": s["absent"],
                    "confidence": [0.0 if i in over else 1.0 for i in range(len(questions) + 1)], "edited": [], "crops": []})
            done["students"] = max(done["students"], len(filled))
        done["exams"] += 1
        if index == 0:
            levels = defaultdict(dict)
            for (po, lo), level in found["matrix"].items():
                levels[po][lo] = level
            save_levels(offering, levels)
    _beside(offering, data, seats, save=True)
    return done


def _free(offering, name):
    names = {n.casefold() for n in offering.assessments.values_list("name", flat=True)}
    title, n = name or _("Exam"), 2
    while title.casefold() in names:
        title, n = f"{name[:90]} {n}", n + 1
    return title


def waiting(offering):
    """Papers of an exam, for the course list."""
    return ScanSheet.objects.filter(session__assessment__offering=offering).aggregate(n=Count("student_number", distinct=True))["n"]
