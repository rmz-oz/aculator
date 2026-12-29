from django.conf import settings

from . import assistant
from .access import role_of
from .demo import DEMO_ROLES, NAMES


def role(request):
    """The signed-in user's role for the masthead (grading.access.role_of), and
    the demo roles when the role switcher is on (#46)."""
    return {
        "role": role_of(request.user) if hasattr(request, "user") else None,
        "ada": {"claude": assistant.enabled(), "mail": bool(settings.SUPPORT_EMAIL)},
        "google_client_id": settings.GOOGLE_CLIENT_ID,
        "email_sign_in": settings.EMAIL_SIGN_IN,
        "demo_roles": [(slug, label, NAMES[username], username) for slug, label, username in DEMO_ROLES] if settings.DEMO else [],
    }
