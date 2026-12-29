"""One field to sign in with: the university email, or the username it belongs to.

With DEMO=1 on a fake database, the four demo people also sign in with their first name, and the same
name is their password. Nothing is stored for that, so a real account can never get a password this way.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .demo import DEMO_ROLES, NAMES, demo_user

DOMAINS = ("acibadem.edu.tr", "live.acibadem.edu.tr")


def _demo_person(typed, password):
    name, at, domain = typed.strip().casefold().partition("@")
    if (at and domain not in DOMAINS) or password.strip().casefold() != name:
        return None
    slug = next((slug for slug, _label, username in DEMO_ROLES if NAMES[username].casefold() == name), None)
    return demo_user(slug) if slug else None


class EmailOrName(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        if settings.DEMO and (person := _demo_person(username, password)):
            return person
        if "@" in username:
            found = get_user_model().objects.filter(email__iexact=username.strip(), is_active=True)[:2]
            if len(found) == 1:  # an address that two accounts share says nothing about who this is
                username = found[0].get_username()
        return super().authenticate(request, username=username, password=password, **kwargs)
