from email import policy
from email.parser import BytesParser
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Read the newest local development email for one recipient."

    def add_arguments(self, parser):
        parser.add_argument("recipient")

    def handle(self, *args, recipient, **options):
        parser = BytesParser(policy=policy.default)
        directory = Path(settings.EMAIL_FILE_PATH)
        for path in sorted(directory.glob("*.log"), key=lambda item: item.stat().st_mtime_ns, reverse=True):
            message = parser.parsebytes(path.read_bytes())
            if str(message["To"]).casefold() == recipient.strip().casefold():
                self.stdout.write(message.get_body(preferencelist=("plain",)).get_content())
                return
        raise CommandError("No local message found for this address.")
