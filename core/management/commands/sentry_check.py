import sentry_sdk
from django.core.management.base import BaseCommand, CommandError


class SentryCheckError(Exception):
    """Raised on purpose so a test error shows up in Sentry."""


class Command(BaseCommand):
    help = "Send a test error to Sentry and print its event id. Needs SENTRY_DSN."

    def handle(self, *args, **options):
        if not sentry_sdk.get_client().is_active():
            raise CommandError("Sentry is off. Set SENTRY_DSN (and SENTRY_ENVIRONMENT), then run this again.")
        try:
            raise SentryCheckError("OfferChat sentry_check: test error, safe to ignore.")
        except SentryCheckError:
            event_id = sentry_sdk.capture_exception()
        sentry_sdk.flush(timeout=10)
        if not event_id:
            raise CommandError("Sentry did not accept the test error.")
        self.stdout.write(f"Sent test error to Sentry. Event id: {event_id}")
