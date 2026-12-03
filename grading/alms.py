import json
from decimal import Decimal, InvalidOperation
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.utils.translation import gettext as _

from .alms_import import ALMSItem

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class ALMSError(Exception):
    """A gradebook error that can be displayed to the instructor."""


def load_gradebook(offering) -> list[ALMSItem]:
    """Fetch the configured Moodle course for an Aculator offering."""
    try:
        course_map = json.loads(settings.ALMS_COURSE_MAP)
    except json.JSONDecodeError as error:
        raise ALMSError(_("The ALMS course mapping is invalid.")) from error

    if not isinstance(course_map, dict):
        raise ALMSError(_("The ALMS course mapping is invalid."))

    course_id = course_map.get(str(offering.pk))
    if type(course_id) is not int or course_id <= 0:
        raise ALMSError(_("This course offering has no ALMS course configured."))

    return normalize_gradebook(_fetch_gradebook(course_id), course_id)


def _fetch_gradebook(course_id):
    try:
        base = urlsplit(settings.ALMS_BASE_URL)
        base.port  # noqa: B018 - raises ValueError for a bad port
    except ValueError as error:
        raise ALMSError(_("The ALMS URL is invalid.")) from error
    local_http = (
        settings.DEBUG
        and base.scheme == "http"
        and base.hostname in {"localhost", "127.0.0.1"}
    )
    if (
        (base.scheme != "https" and not local_http)
        or not base.hostname
        or base.username is not None
        or base.password is not None
        or base.query
        or base.fragment
        or not settings.ALMS_TOKEN
    ):
        raise ALMSError(_(
            "ALMS requires a token and an HTTPS URL. Local HTTP is allowed in debug mode."
        ))

    body = urlencode({
        "wstoken": settings.ALMS_TOKEN,
        "wsfunction": "gradereport_user_get_grade_items",
        "moodlewsrestformat": "json",
        "courseid": course_id,
    })
    path = f"{base.path.rstrip('/')}/webservice/rest/server.php"

    try:
        connection_class = HTTPConnection if local_http else HTTPSConnection
        connection = connection_class(base.hostname, port=base.port, timeout=15)

    except ValueError as error:
        raise ALMSError(_("The ALMS URL is invalid.")) from error

    try:
        connection.request(
            "POST",
            path,
            body=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        response = connection.getresponse()
        if response.status != 200:
            raise ALMSError(_("ALMS did not return a gradebook. Check the service settings."))
        content = response.read(MAX_RESPONSE_BYTES + 1)
    except (OSError, HTTPException) as error:
        raise ALMSError(_("Could not connect to ALMS. Try again.")) from error
    finally:
        connection.close()

    if len(content) > MAX_RESPONSE_BYTES:
        raise ALMSError(_("The ALMS gradebook response is too large."))

    try:
        return json.loads(content, parse_float=Decimal)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ALMSError(_("ALMS returned an unreadable gradebook.")) from error


def normalize_gradebook(payload, course_id) -> list[ALMSItem]:
    """Group Moodle's per-user grades by grade item for the preview."""
    if not isinstance(payload, dict):
        raise ALMSError(_("ALMS returned an unexpected gradebook."))
    if payload.get("exception") or payload.get("errorcode"):
        raise ALMSError(_("ALMS rejected the gradebook request. Check the token and course access."))
    if payload.get("warnings"):
        raise ALMSError(_("ALMS returned warnings for this gradebook. Check the course and service access."))

    user_grades = payload.get("usergrades")
    if not isinstance(user_grades, list):
        raise ALMSError(_("ALMS returned an unexpected gradebook."))

    items: dict[str, ALMSItem] = {}
    users_by_number = {}

    try:
        for user in user_grades:
            if user["courseid"] != course_id:
                raise ALMSError(_("ALMS returned grades for a different course."))

            number = user["useridnumber"].strip()
            if number:
                previous_user_id = users_by_number.setdefault(number, user["userid"])
                if previous_user_id != user["userid"]:
                    raise ALMSError(_("Multiple ALMS users share the same student number."))

            for grade in user["gradeitems"]:
                if grade["itemtype"] not in {"mod", "manual"}:
                    continue
                if grade.get("scaleid") or grade.get("outcomeid"):
                    continue
                if grade.get("gradeneedsupdate"):
                    raise ALMSError(_("ALMS reports grades that still need recalculation."))

                # A grade may be hidden or have no numeric range.
                if "grademax" not in grade or "grademin" not in grade:
                    continue
                minimum = Decimal(str(grade["grademin"]))
                maximum = Decimal(str(grade["grademax"]))
                if not minimum.is_finite() or not maximum.is_finite():
                    raise ALMSError(_("ALMS returned an invalid grade range."))
                if minimum != 0 or maximum <= 0:
                    continue

                item_id = str(grade["id"])
                item = items.setdefault(item_id, {
                    "id": item_id,
                    "name": grade.get("itemname") or f"#{item_id}",
                    "max_score": str(maximum),
                    "grades": [],
                })
                if Decimal(item["max_score"]) != maximum:
                    raise ALMSError(_("An ALMS grade item has inconsistent maximum scores."))

                raw_score = grade.get("graderaw")
                item["grades"].append({
                    "student_number": number,
                    "score": None if raw_score is None else str(raw_score),
                })
    except (AttributeError, InvalidOperation, KeyError, TypeError) as error:
        raise ALMSError(_("ALMS returned an unexpected gradebook.")) from error

    return sorted(items.values(), key=lambda item: (item["name"], item["id"]))
