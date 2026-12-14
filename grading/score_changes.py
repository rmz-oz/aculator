"""Score change notice (#52): which PO moved, and by how much.

The profile says it in one line, comparing with what the student saw there
last time (SeenScores). With SCORE_CHANGE_EMAIL on, the students whose scores
a grade change moved also get an email, comparing the score tables before and
after the refresh (grading.signals). Only POs the student has already seen
as numbers on their profile are named: a first score is not a change, and a
score of one grade shows as "1 grade", not a number (#42). A student who has
never opened their profile gets no email.
"""

import contextvars
import logging
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage, get_connection
from django.core.signals import request_finished
from django.db import connections
from django.urls import reverse
from django.utils import translation
from django.utils.formats import number_format
from django.utils.translation import gettext as _

from .models import Enrollment, SeenScores
from .services import display

logger = logging.getLogger(__name__)


def _po_order(code):
    digits = "".join(ch for ch in code if ch.isdigit())
    return int(digits) if digits else 0, code


def moved(before, after):
    """POs whose shown score differs, as dicts of code, old, new, delta and its size, in PO order.

    `before` and `after` map PO codes to shown scores (Decimal or str).
    """
    found = []
    for code in sorted(after, key=_po_order):
        if code not in before or after[code] is None or before[code] is None:
            continue
        old, new = Decimal(before[code]), Decimal(after[code])
        if old != new:
            found.append({"code": code, "old": old, "new": new, "delta": new - old, "size": abs(new - old)})
    return found


def seen_since_last_visit(student, shown):
    """What moved since the student last opened their profile; remembers today's scores.

    `shown` maps PO codes to the scores the profile shows as numbers. The first
    visit only remembers.
    """
    current = {code: str(score) for code, score in shown.items() if score is not None}
    seen, created = SeenScores.objects.get_or_create(student=student, defaults={"scores": current})
    if created:
        return []
    found = moved(seen.scores, current)
    if seen.scores != current:
        seen.scores = current
        seen.save(update_fields=["scores", "seen_at"])
    return found


def students_of(offerings, using="default"):
    if not offerings:
        return set()
    with connections[using].cursor() as cursor:
        cursor.execute(
            "SELECT DISTINCT student_id FROM grading_enrollment WHERE offering_id = ANY(%s)",
            [list(offerings)],
        )
        return {row[0] for row in cursor.fetchall()}


def shown_scores(students, using="default"):
    """{student_id: {PO code: shown score}} from the cross-course score table."""
    scores = {student: {} for student in students}
    if not students:
        return scores
    with connections[using].cursor() as cursor:
        cursor.execute(
            """
            SELECT s.student_id, po.code, s.score
            FROM cross_course_po_scores s
            JOIN grading_programoutcome po ON po.id = s.program_outcome_id
            WHERE s.student_id = ANY(%s)
            """,
            [list(students)],
        )
        for student, code, score in cursor.fetchall():
            scores[student][code] = display(score)
    return scores


def _line(change):
    values = {
        "code": change["code"],
        "old": number_format(change["old"], 1),
        "new": number_format(change["new"], 1),
        "delta": number_format(change["size"], 1),
    }
    if change["delta"] > 0:
        return _("%(code)s up %(delta)s, from %(old)s to %(new)s") % values
    return _("%(code)s down %(delta)s, from %(old)s to %(new)s") % values


def courses_of(students, offerings, using="default"):
    """{student_id: "CSE301 Algorithms, ..."}: the changed courses each student takes."""
    if not offerings:
        return {}
    found = {}
    rows = (
        Enrollment.objects.using(using)
        .filter(student__in=students, offering__in=offerings)
        .order_by("offering__course__code")
        .values_list("student_id", "offering__course__code", "offering__course__name")
    )
    for student, code, name in rows:
        found.setdefault(student, []).append(f"{code} {name}")
    return {student: ", ".join(names) for student, names in found.items()}


def _message(user, changes, courses=""):
    """Subject and body in every language of the site: the app does not know which one the student reads.

    `courses` names where the grades came from, so the student knows which
    course to look at (audit, December 4).
    """
    subjects, parts = [], []
    for language, _name in settings.LANGUAGES:
        with translation.override(language):
            subjects.append(_("Your program outcome scores changed"))
            if courses:
                lead = _("New grades in %(courses)s moved your program outcome scores:") % {"courses": courses}
            else:
                lead = _("New grades moved your program outcome scores:")
            parts.append(lead + "\n\n" + "\n".join(_line(change) for change in changes))
    body = "\n\n".join(parts)
    if settings.SITE_URL:
        body += "\n\n" + settings.SITE_URL.rstrip("/") + reverse("student_profile", args=[user.pk])
    return " / ".join(dict.fromkeys(subjects)), body


def email_changes(before, after, using="default", offerings=()):
    """Email each student whose shown PO scores moved between `before` and `after`.

    Returns (sent, failed). Each message goes on its own, so one address the
    mail server refuses does not stop the others.
    """
    changed = {student: moved(before.get(student, {}), scores) for student, scores in after.items()}
    changed = {student: found for student, found in changed.items() if found}
    if not changed:
        return 0, 0
    users = get_user_model().objects.using(using).filter(pk__in=changed, is_active=True).exclude(email="")
    # Only POs the student has seen as numbers on their profile: one shown as
    # "1 grade" there had no number to move from (#42). One query for all.
    seen = dict(SeenScores.objects.using(using).filter(student__in=changed).values_list("student", "scores"))
    courses = courses_of(changed, offerings, using)
    sent = failed = 0
    with get_connection() as connection:
        for user in users:
            changes = [change for change in changed[user.pk] if change["code"] in seen.get(user.pk, {})]
            if not changes:
                continue
            subject, body = _message(user, changes, courses.get(user.pk, ""))
            try:
                EmailMessage(subject, body, None, [user.email], connection=connection).send()
                sent += 1
            except Exception:
                failed += 1
                logger.exception("score change email to user %s failed", user.pk)
    return sent, failed


# Emails a request queued, sent once its response has gone out (audit,
# December 4): a slow mail server no longer holds up the instructor's save.
_queued = contextvars.ContextVar("queued_score_emails", default=None)


def send(before, after, using="default", offerings=()):
    """Email the changes, logging instead of raising: the scores are saved already."""
    try:
        sent, failed = email_changes(before, after, using, offerings)
    except Exception:
        logger.exception("score change email failed for %d students", len(after))
        return
    if failed:
        logger.error("score change email: %d sent, %d failed", sent, failed)


def after_response(func, *args):
    """Inside a request, run `func(*args)` once its response has gone out; anywhere else, now."""
    queue = _queued.get()
    if queue is None:
        func(*args)
    else:
        queue.append((func, args))


def send_after_response(before, after, using="default", offerings=()):
    """Inside a request, queue the emails for after its response; anywhere else, send now."""
    after_response(send, before, after, using, offerings)


class SendAfterResponseMiddleware:
    """Opens the queue for this request. Django sends request_finished after the
    server has written the response, and that sends what the request queued."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _queued.set([])
        return self.get_response(request)


def _send_queued(**kwargs):
    queue = _queued.get()
    _queued.set(None)
    for func, args in queue or ():
        func(*args)


request_finished.connect(_send_queued, dispatch_uid="grading.score_changes.send_queued")
