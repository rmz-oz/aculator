"""Notify staff when an anonymous department PO mean crosses below target."""

import logging
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage, get_connection
from django.db import connections
from django.db.models import Q
from django.urls import reverse
from django.utils import translation
from django.utils.formats import number_format
from django.utils.translation import gettext as _

from .access import HEAD, INSTRUCTOR
from .models import Term
from .services import DEPARTMENT_MIN_STUDENTS, SEASON_ORDER, display
from .target import po_target

logger = logging.getLogger(__name__)


def snapshot(using):
    with connections[using].cursor() as cursor:
        cursor.execute(
            """SELECT po.code, d.score FROM department_po_means d
            JOIN grading_programoutcome po ON po.id = d.program_outcome_id
            WHERE d.students >= %s""",
            [DEPARTMENT_MIN_STUDENTS],
        )
        return {code: display(score) for code, score in cursor.fetchall()}


def crossings(before, after, target):
    return {code: (before[code], score) for code, score in after.items()
            if score is not None and before.get(code) is not None and before[code] >= target > score}


def current_term(using="default"):
    """The latest term that has an offering: its instructors can still act on a weak PO."""
    terms = Term.objects.using(using).filter(offerings__isnull=False).distinct()
    return max(terms, key=lambda t: (t.year, SEASON_ORDER[t.season]), default=None)


def recipients(code, using="default"):
    """Head, superusers and this term's instructors of a course mapped to the PO."""
    teaching = Q(pk__in=[])
    term = current_term(using)
    if term is not None:
        teaching = Q(
            groups__name=INSTRUCTOR,
            teaching__term=term,
            teaching__learning_outcomes__po_weights__component__program_outcome__code=code,
        )
    users = get_user_model().objects.using(using).filter(is_active=True).exclude(email="")
    return list(users.filter(Q(groups__name=HEAD) | Q(is_superuser=True) | teaching)
                .values_list("email", flat=True).distinct())


def message(code, old, new):
    """Subject and body in every language of the site, like the student emails."""
    target = Decimal(po_target())
    subjects, parts = [], []
    for language, _name in settings.LANGUAGES:
        with translation.override(language):
            values = {
                "code": code,
                "old": number_format(old, 1),
                "new": number_format(new, 1),
                "target": number_format(target, 0),
            }
            subjects.append(_("%(code)s is below target") % values)
            parts.append(_("The department score of %(code)s fell from %(old)s to %(new)s; "
                           "the target is %(target)s.") % values)
    body = "\n\n".join(parts)
    if settings.SITE_URL:
        body += "\n\n" + settings.SITE_URL.rstrip("/") + reverse("home") + "?view=skills"
    return " / ".join(dict.fromkeys(subjects)), body


def send(before, after, using="default"):
    """Send one alert per crossing and distinct eligible email address."""
    for code, (old, new) in crossings(before, after, Decimal(po_target())).items():
        try:
            subject, body = message(code, old, new)
            with get_connection() as connection:
                for email in recipients(code, using):
                    try:
                        EmailMessage(subject, body, None, [email], connection=connection).send()
                    except Exception:
                        logger.exception("Weak PO email failed for %s", code)
        except Exception:
            logger.exception("Weak PO notification failed for %s", code)
