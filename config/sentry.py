"""Error tracking with Sentry (#42).

Sentry starts only when SENTRY_DSN is set, so local runs, tests and CI never
contact it. Reports must never contain passwords, meeting notes or AI summaries:
request bodies, cookies, query strings and local variables are never sent, and
scrub_event() removes anything that slips through before an event leaves.
"""
import re

import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration

FILTERED = "[Filtered]"
# Request headers worth keeping for debugging. Everything else (Cookie,
# Authorization, X-CSRFToken, Referer with its query string...) is dropped.
SAFE_HEADERS = {"host", "user-agent", "accept", "content-type", "content-length"}
SENSITIVE_KEY = re.compile(
    r"pass|secret|token|api.?key|auth|cookie|session|csrf|notes?$|summar|dsn|database_?url|credential",
    re.IGNORECASE,
)
# Database error messages can quote user data, e.g. PostgreSQL's
# "DETAIL: Failing row contains (..., notes, ...)" or "invalid input syntax: "<value>"".
# Their text is replaced; the exception type and stack trace are kept for debugging.
DB_ERROR_MODULES = ("django.db", "psycopg", "sqlite3")
ROW_DATA = re.compile(r"DETAIL:|Failing row contains|Key \(", re.IGNORECASE)


def _quotes_row_data(text):
    return isinstance(text, str) and bool(ROW_DATA.search(text))


def _redact(value):
    """Replace values under sensitive-looking keys anywhere in nested data."""
    if isinstance(value, dict):
        return {k: FILTERED if isinstance(k, str) and SENSITIVE_KEY.search(k) else _redact(v)
                for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def _frames(event):
    for container in ("exception", "threads"):
        for item in (event.get(container) or {}).get("values") or []:
            yield from ((item.get("stacktrace") or {}).get("frames") or [])


def scrub_event(event, hint=None):
    """before_send hook: strip anything that could hold user data."""
    try:
        request = event.get("request")
        if isinstance(request, dict):
            for key in ("data", "cookies", "query_string", "env"):
                request.pop(key, None)
            headers = request.get("headers") or {}
            request["headers"] = {k: v for k, v in headers.items() if k.lower() in SAFE_HEADERS}
        for frame in _frames(event):
            frame.pop("vars", None)
        for exception in (event.get("exception") or {}).get("values") or []:
            module = exception.get("module") or ""
            if module.startswith(DB_ERROR_MODULES) or _quotes_row_data(exception.get("value")):
                exception["value"] = FILTERED
        logentry = event.get("logentry")
        if isinstance(logentry, dict):
            logentry.pop("params", None)
            for key in ("message", "formatted"):
                if _quotes_row_data(logentry.get(key)):
                    logentry[key] = FILTERED
        if _quotes_row_data(event.get("message")):
            event["message"] = FILTERED
        user = event.get("user")
        if isinstance(user, dict):
            event["user"] = {"id": user["id"]} if "id" in user else {}
        breadcrumbs = event.get("breadcrumbs")
        crumbs = breadcrumbs.get("values", []) if isinstance(breadcrumbs, dict) else breadcrumbs or []
        for crumb in crumbs:
            crumb.pop("data", None)
            if _quotes_row_data(crumb.get("message")):
                crumb["message"] = FILTERED
        return _redact(event)
    except Exception:
        # If the event has an unexpected shape, drop it rather than risk a leak.
        return None


def init_sentry(dsn, environment="development", release=None):
    """Start Sentry if a DSN is configured. Returns True when it was started."""
    if not dsn:
        return False
    sentry_sdk.init(
        dsn=dsn,
        environment=environment or "development",
        release=release or None,
        integrations=[DjangoIntegration()],
        send_default_pii=False,
        max_request_body_size="never",
        include_local_variables=False,
        traces_sample_rate=0,
        before_send=scrub_event,
    )
    return True
