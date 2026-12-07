"""Read-only: print the image Worker heartbeat. Exit code 1 unless FRESH."""
import json

from django.core.management.base import BaseCommand, CommandError

from apps.ai_core.image_generation import worker_heartbeat


class Command(BaseCommand):
    help = "Show the image Worker heartbeat (FRESH/STALE/MISSING/UNAVAILABLE)."

    def handle(self, *args, **options):
        report = worker_heartbeat.read()
        self.stdout.write(json.dumps(report, sort_keys=True))
        if report["status"] != "FRESH":
            raise CommandError("IMAGE_WORKER_HEARTBEAT_" + report["status"])
