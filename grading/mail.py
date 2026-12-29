"""Sends the site's emails over https with Brevo, for hosts that block SMTP (Render's free plan)."""

import json
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

URL = "https://api.brevo.com/v3/smtp/email"


class BrevoBackend(BaseEmailBackend):
    def send_messages(self, messages):
        sent = 0
        for message in messages:
            try:
                self._send(message)
                sent += 1
            except (OSError, ValueError):  # HTTPError and URLError are OSErrors
                if not self.fail_silently:
                    raise
        return sent

    def _send(self, message):
        name, address = parseaddr(message.from_email or settings.DEFAULT_FROM_EMAIL)
        body = {
            "sender": {"email": address, "name": name or "aculator"},
            "to": [{"email": to} for to in message.to],
            "subject": message.subject,
            "textContent": message.body,
        }
        if message.reply_to:
            body["replyTo"] = {"email": message.reply_to[0]}
        request = urllib.request.Request(URL, json.dumps(body).encode(), {
            "api-key": settings.BREVO_API_KEY, "content-type": "application/json", "accept": "application/json",
        })
        with urllib.request.urlopen(request, timeout=settings.EMAIL_TIMEOUT):
            pass
