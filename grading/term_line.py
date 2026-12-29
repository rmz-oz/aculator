"""The line that opens a course's report: its assessments by date, and the one job that is waiting."""

from django.db.models import Count
from django.urls import reverse
from django.utils.formats import date_format, localize
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from .board import HOMEWORK
from .models import ScanSheet

CURRENT = 60  # days after the last date in which today is still marked on the line


def term_line(assessments, averages, rows, today):
    """The stops in order, today's place in percent, and which stop is the next job; None without assessments."""
    if not assessments:
        return None
    read = dict(ScanSheet.objects.filter(session__assessment__in=assessments).values_list("session__assessment").annotate(n=Count("pk")))
    stops = []
    for index, (work, average) in enumerate(zip(assessments, averages, strict=True)):
        marked = sum(row["raw_cells"][index]["state"] != "missing" for row in rows)
        stops.append({"work": work, "average": None if average is None else localize(average), "marked": marked, "day": work.held_on,
                      "exam": bool(work.questions) or not HOMEWORK.search(work.name)})
    # In the order they happened; what has no day yet comes last.
    stops.sort(key=lambda s: (s["day"] is None, s["day"] or today, s["work"].name))
    now = _places(stops, today)
    for stop in stops:
        work = stop["work"]
        stop.update({
            "size": round(10 + 5 * float(work.percent or 4) ** 0.5),
            "when": date_format(stop["day"], "j M") if stop["day"] else _("No date yet"),
            "says": _job(stop, len(rows), read.get(work.pk, 0), today),
            "phone": reverse("scan_start", args=[work.pk]) if stop["exam"] and not stop["marked"] else "",
            "file": reverse("grade_import", args=[work.pk]),
            "shows": stop["average"] if stop["average"] is not None else str(len(rows) or "?") if stop["exam"] else "0",
        })
    waiting = [s for s in stops if not s["marked"]]
    late = [s for s in waiting if s["day"] and s["day"] < today]
    # What is over and has no marks, the heaviest first; else what comes next; else the last one marked.
    job = max(late, key=lambda s: s["work"].percent or 0) if late else waiting[0] if waiting else stops[-1]
    job["next"] = True
    return {"stops": stops, "now": now, "job": job}


def _places(stops, today):
    """Give every stop its place in percent, by date but never closer than a name needs; return today's place."""
    dated = [s for s in stops if s["day"]]
    room = 100 / max(len(stops), 1) * 0.8
    right = 100 - room / 2 - room * (len(stops) - len(dated))
    marks = [s["day"] for s in dated]
    current = bool(marks) and (today - marks[-1]).days <= CURRENT and (marks[0] - today).days <= CURRENT
    if marks:
        first, last = min(marks[0], today) if current else marks[0], max(marks[-1], today) if current else marks[-1]
        days = max((last - first).days, 1)
        for i, stop in enumerate(dated):
            at = room / 2 + (right - room / 2) * (stop["day"] - first).days / days
            stop["at"] = max(at, dated[i - 1]["at"] + room) if i else at
        limit = right
        for stop in reversed(dated):  # pushed over the end: back, each making room for the next
            stop["at"] = limit = min(stop["at"], limit)
            limit -= room
    for i, stop in enumerate(stops[len(dated):]):
        stop["at"] = right + room * (i + 1) if marks else room / 2 + (100 - room) * i / max(len(stops) - 1, 1)
    if not current:
        return None
    before, after = [s for s in dated if s["day"] <= today], [s for s in dated if s["day"] > today]
    if before and after:
        a, b = before[-1], after[0]
        return a["at"] + (b["at"] - a["at"]) * (today - a["day"]).days / (b["day"] - a["day"]).days
    return min(before[-1]["at"] + room / 2, 100) if before else max(after[0]["at"] - room / 2, 0)


def _job(stop, students, read, today):
    values = {"name": stop["work"].name, "n": students}
    if stop["marked"]:
        if stop["marked"] < students:
            return _("%(name)s: %(marked)s of %(n)s students have a mark") % {**values, "marked": stop["marked"]}
        return _("%(name)s is marked, the class average is %(average)s") % {**values, "average": stop["average"]}
    if read:
        return ngettext("%(n)s %(name)s paper is read, its marks are not entered", "%(n)s %(name)s papers are read, their marks are not entered", read) % {**values, "n": read}
    if stop["day"] is None:
        return _("%(name)s has no date yet") % values
    if stop["day"] == today:
        return _("%(name)s is today") % values
    if stop["day"] > today:
        return _("%(name)s is on %(day)s") % {**values, "day": date_format(stop["day"], "j F")}
    if stop["exam"] and not students:
        return _("The %(name)s papers are waiting for their marks") % values
    if stop["exam"]:
        return ngettext("%(n)s %(name)s paper is waiting for its marks", "%(n)s %(name)s papers are waiting for their marks", students) % values
    return _("%(name)s has no marks yet") % values
