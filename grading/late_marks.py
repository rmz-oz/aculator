"""Exams and homework whose day has passed and which have no mark yet: the head's list, with a reminder for the instructors."""

from django.db.models import Exists, OuterRef
from django.utils import timezone

from . import cover
from .models import Assessment, Grade, MarkReminder


def is_exam(work, homework):
    return bool(work.questions) or not homework.search(work.name)


def late_marks(user, today=None):
    """One row per piece of work, the oldest first. A course without a class list counts with its exams only."""
    from .board import HOMEWORK  # board.py asks here too

    today = today or timezone.localdate()
    found = (
        Assessment.objects.filter(held_on__lt=today)
        .filter(~Exists(Grade.objects.filter(assessment=OuterRef("pk"))))
        .select_related("offering__course", "offering__term", "reminder")
        .prefetch_related("offering__instructors")
        .order_by("held_on", "pk")
    )
    rows = []
    for work in found:
        students = work.offering.enrollments.count()
        if not students and not (cover.enabled() and is_exam(work, HOMEWORK)):
            continue
        teachers = list(work.offering.instructors.all())
        reminder = getattr(work, "reminder", None)
        rows.append({
            "work": work, "course": work.offering.course, "students": students, "days": (today - work.held_on).days,
            "own": user in teachers, "others": [t.first_name or t.username for t in teachers if t != user],
            "reminded": reminder.sent_at if reminder else None,
            "today": bool(reminder) and timezone.localtime(reminder.sent_at).date() == today,
        })
    return rows


def remind(work, user):
    MarkReminder.objects.update_or_create(assessment=work, defaults={"sent_by": user, "sent_at": timezone.now()})
