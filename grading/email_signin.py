"""Signing in with a link sent by email, for instructors.

The link holds a signed user id and a fingerprint of the account. It works for
15 minutes and once: signing in changes last_login, and with it the fingerprint.
The page says the same thing for every address, so it does not tell which ones
have an account, and the email leaves after the response for the same reason.
"""

import logging

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.cache import cache
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import translation
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext as _

from .access import INSTRUCTOR, role_of

logger = logging.getLogger(__name__)

SALT = "grading.email_signin"
MINUTES = 15
PER_ADDRESS = 5  # links an hour
PER_DAY = 200  # for everybody together


class EmailLinkForm(forms.Form):
    email = forms.EmailField(max_length=254)


def _fingerprint(user):
    return salted_hmac(SALT, f"{user.pk}|{user.password}|{user.last_login}|{user.email}", algorithm="sha256").hexdigest()[:32]


def make_token(user):
    return signing.dumps([user.pk, _fingerprint(user)], salt=SALT)


def user_of(token):
    """The instructor a link belongs to, or None when it is old, used or changed."""
    try:
        pk, fingerprint = signing.loads(token, salt=SALT, max_age=MINUTES * 60)
    except (signing.BadSignature, ValueError, TypeError):
        return None
    user = get_user_model().objects.filter(pk=pk).first()
    if user is None or role_of(user) != INSTRUCTOR or not constant_time_compare(fingerprint, _fingerprint(user)):
        return None
    return user


def allowed(address):
    digest = salted_hmac(SALT, address.lower(), algorithm="sha256").hexdigest()
    for key, limit, seconds in ((f"link-{digest}", PER_ADDRESS, 3600), ("link-all", PER_DAY, 86400)):
        cache.add(key, 0, seconds)
        try:
            if cache.incr(key) > limit:
                return False
        except ValueError:  # it ran out in between
            return False
    return True


def send_link(address, site):
    """Email the link if exactly this address belongs to an instructor."""
    for user in get_user_model().objects.filter(email__iexact=address, is_active=True):
        if role_of(user) != INSTRUCTOR:
            continue
        url = (settings.SITE_URL or site).rstrip("/") + reverse("email_enter", args=[make_token(user)])
        subjects, parts = [], []
        for language, _name in settings.LANGUAGES:
            with translation.override(language):
                subjects.append(_("Your sign-in link for aculator"))
                parts.append(_("Hello %(name)s, open this link to sign in. It works once, for %(minutes)d minutes.")
                             % {"name": user.first_name or user.username, "minutes": MINUTES})
        parts.append(url)
        parts.append("If you did not ask for it, you can ignore this email. / Siz istemediyseniz bu e-postayı yok sayabilirsiniz.")
        try:
            send_mail(" / ".join(dict.fromkeys(subjects)), "\n\n".join(parts), None, [user.email])
        except Exception:
            logger.exception("sign-in link could not be sent")
