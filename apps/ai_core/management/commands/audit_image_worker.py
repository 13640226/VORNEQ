"""Standalone read-only check, not permission to start or deploy a worker."""
import json
from django.core.management.base import BaseCommand
from apps.ai_core.image_generation.worker_preflight import preflight


class Command(BaseCommand):
    help = "Check dedicated Staging image worker runtime without queue or ledger writes."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--expected-sha", required=True)

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(preflight(options["expected_sha"]), sort_keys=True))
