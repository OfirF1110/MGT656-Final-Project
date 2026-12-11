"""Error tracking (#42). No test needs SENTRY_DSN and none uses the network."""
import json
from io import StringIO
from unittest.mock import patch

import sentry_sdk
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.urls import path
from sentry_sdk.transport import Transport

from config import sentry as sentry_config
from config.sentry import init_sentry, scrub_event
from core import views


def boom(request):
    raise RuntimeError("Test error from a view")


CONTACT_NOTES = "Met Priya at the alumni mixer, she will refer me"
# The text PostgreSQL puts in a constraint error: it quotes the whole row, notes included.
DB_ROW_ERROR = ('new row for relation "contacts_contact" violates check constraint "contact_stage_valid"\n'
                f'DETAIL:  Failing row contains (7, Priya, bogus, {CONTACT_NOTES}).')


def boom_db(request):
    raise IntegrityError(DB_ROW_ERROR)


# Used as ROOT_URLCONF below so a view can fail on purpose without adding a public error URL.
urlpatterns = [path("boom/", boom), path("boom-db/", boom_db), path("health/", views.health)]


class MemoryTransport(Transport):
    """Keeps events in memory instead of sending them to Sentry."""

    def __init__(self, options=None):
        super().__init__(options)
        self.events = []

    def capture_envelope(self, envelope):
        event = envelope.get_event()
        if event is not None:
            self.events.append(event)


FAKE_DSN = "https://public@o0.ingest.invalid/0"
SECRETS = ("Hunter2-Password!", "Met Amy at Goldman, she will refer me", "Amy offered a referral.", "sessionid-value")


class SentryOffByDefaultTests(TestCase):
    def test_app_runs_without_dsn(self):
        self.assertFalse(sentry_sdk.get_client().is_active())
        self.assertEqual(self.client.get("/health/").json(), {"status": "ok"})

    @patch("config.sentry.sentry_sdk.init")
    def test_no_dsn_means_no_init(self, init):
        for dsn in ("", None):
            self.assertFalse(init_sentry(dsn, "staging"))
        init.assert_not_called()

    @patch("config.sentry.sentry_sdk.init")
    def test_dsn_starts_sentry_with_private_settings(self, init):
        self.assertTrue(init_sentry(FAKE_DSN, "staging", "abc123"))
        options = init.call_args.kwargs
        self.assertEqual(options["dsn"], FAKE_DSN)
        self.assertEqual(options["environment"], "staging")
        self.assertEqual(options["release"], "abc123")
        self.assertIs(options["send_default_pii"], False)
        self.assertEqual(options["max_request_body_size"], "never")
        self.assertIs(options["include_local_variables"], False)
        self.assertEqual(options["traces_sample_rate"], 0)
        self.assertIs(options["before_send"], scrub_event)

    @patch("config.sentry.sentry_sdk.init")
    def test_environment_defaults_to_development(self, init):
        init_sentry(FAKE_DSN, "")
        self.assertEqual(init.call_args.kwargs["environment"], "development")


class ScrubEventTests(TestCase):
    def synthetic_event(self):
        password, notes, summary, session = SECRETS
        return {
            "request": {
                "url": "https://offerchat-staging.onrender.com/summaries/",
                "method": "POST",
                "query_string": f"notes={notes}",
                "data": {"notes": notes, "password": password},
                "cookies": {"sessionid": session},
                "env": {"REMOTE_ADDR": "203.0.113.5"},
                "headers": {"Cookie": f"sessionid={session}", "Authorization": f"Basic {password}",
                            "X-Csrftoken": "csrf", "Referer": f"https://x/?notes={notes}", "User-Agent": "Firefox"},
            },
            "user": {"id": "7", "email": "amy@example.com", "username": "amy"},
            "exception": {"values": [{"type": "RuntimeError", "value": "boom", "stacktrace": {"frames": [
                {"function": "summarize", "vars": {"notes": notes, "summary": summary, "password": password}},
            ]}}]},
            "breadcrumbs": {"values": [{"category": "query", "message": "SELECT 1", "data": {"params": [password]}}]},
            "extra": {"summary": summary, "form": {"password": password, "notes": notes}, "safe": "kept"},
        }

    def test_removes_passwords_notes_and_summaries(self):
        event = scrub_event(self.synthetic_event(), {})
        dumped = json.dumps(event)
        for secret in SECRETS:
            self.assertNotIn(secret, dumped)
        request = event["request"]
        for key in ("data", "cookies", "query_string", "env"):
            self.assertNotIn(key, request)
        self.assertEqual(request["headers"], {"User-Agent": "Firefox"})
        self.assertEqual(event["user"], {"id": "7"})
        self.assertNotIn("vars", event["exception"]["values"][0]["stacktrace"]["frames"][0])
        self.assertEqual(event["extra"]["safe"], "kept")
        self.assertEqual(event["exception"]["values"][0]["type"], "RuntimeError")

    def test_database_error_text_with_row_data_is_removed(self):
        event = scrub_event({
            "exception": {"values": [
                {"type": "CheckViolation", "module": "psycopg.errors", "value": DB_ROW_ERROR},
                {"type": "IntegrityError", "module": "django.db.utils", "value": DB_ROW_ERROR},
                {"type": "DataError", "module": "psycopg.errors",
                 "value": f'invalid input syntax for type date: "{CONTACT_NOTES}"'},
                {"type": "ValueError", "module": "builtins", "value": f"wrapped: {DB_ROW_ERROR}"},
                {"type": "RuntimeError", "module": "builtins", "value": "safe message"},
            ]},
            "logentry": {"message": "%s", "params": [CONTACT_NOTES], "formatted": DB_ROW_ERROR},
            "message": DB_ROW_ERROR,
            "breadcrumbs": {"values": [{"category": "django.db", "message": DB_ROW_ERROR}]},
        }, {})
        self.assertNotIn(CONTACT_NOTES, json.dumps(event))
        values = event["exception"]["values"]
        self.assertEqual([v["type"] for v in values],
                         ["CheckViolation", "IntegrityError", "DataError", "ValueError", "RuntimeError"])
        self.assertEqual(values[-1]["value"], "safe message")

    def test_unexpected_shape_drops_event(self):
        self.assertIsNone(scrub_event({"request": {"headers": ["not", "a", "dict"]}}, {}))

    def test_minimal_event_passes(self):
        self.assertEqual(scrub_event({"message": "hello"}, None), {"message": "hello"})


@override_settings(ROOT_URLCONF="core.test_sentry")
class ErrorReachesTrackerTests(TestCase):
    """Runs the real Sentry SDK with our settings, but events stay in memory."""

    def setUp(self):
        self.transport = MemoryTransport()
        real_init = sentry_sdk.init

        def init_in_memory(**options):
            return real_init(transport=self.transport, **options)

        with patch.object(sentry_config.sentry_sdk, "init", side_effect=init_in_memory):
            self.assertTrue(init_sentry(FAKE_DSN, "staging"))
        self.addCleanup(self.stop_sentry)

    def stop_sentry(self):
        sentry_sdk.get_client().close()
        sentry_sdk.get_global_scope().set_client(None)  # back to off, as in every other test

    def test_unhandled_view_error_is_reported_without_private_data(self):
        password, notes, summary, session = SECRETS
        user = get_user_model().objects.create_user("sentry-user", password=password)
        client = Client(raise_request_exception=False)
        client.force_login(user)
        client.cookies["sessionid"] = session
        with self.assertLogs("django.request", "ERROR"):
            response = client.post(f"/boom/?notes={notes}", {"notes": notes, "summary": summary, "password": password},
                                   HTTP_AUTHORIZATION=f"Basic {password}")
        self.assertEqual(response.status_code, 500)
        sentry_sdk.flush()
        self.assertEqual(len(self.transport.events), 1)
        event = self.transport.events[0]
        self.assertEqual(event["environment"], "staging")
        self.assertEqual(event["exception"]["values"][-1]["type"], "RuntimeError")
        dumped = json.dumps(event, default=str)
        for secret in SECRETS:
            self.assertNotIn(secret, dumped)
        self.assertNotIn(user.username, dumped)

    def test_database_error_does_not_leak_contact_notes(self):
        client = Client(raise_request_exception=False)
        with self.assertLogs("django.request", "ERROR"):
            self.assertEqual(client.get("/boom-db/").status_code, 500)
        sentry_sdk.flush()
        self.assertEqual(len(self.transport.events), 1)
        event = self.transport.events[0]
        self.assertEqual(event["exception"]["values"][-1]["type"], "IntegrityError")
        self.assertNotIn(CONTACT_NOTES, json.dumps(event, default=str))

    def test_health_still_ok_with_sentry_on(self):
        self.assertEqual(Client().get("/health/", secure=True).json(), {"status": "ok"})

    def test_sentry_check_command_reports_a_test_error(self):
        out = StringIO()
        call_command("sentry_check", stdout=out)
        self.assertIn("Event id:", out.getvalue())
        self.assertEqual(len(self.transport.events), 1)
        self.assertEqual(self.transport.events[0]["exception"]["values"][-1]["type"], "SentryCheckError")


class SentryCheckCommandTests(TestCase):
    def test_refuses_when_sentry_is_off(self):
        with self.assertRaisesMessage(CommandError, "SENTRY_DSN"):
            call_command("sentry_check")
