"""Retention purge for MEMORY-01 (expired rows and trash past retention).

Not scheduled by this PR. Prints counts only, never content.
"""
from django.core.management.base import BaseCommand

from apps.memory import services


class Command(BaseCommand):
    help = "Permanently delete expired memories and trashed memories past the retention window."

    def handle(self, *args, **options):
        counts = services.purge()
        self.stdout.write(f"memory_purge expired={counts['EXPIRED']} trash={counts['TRASH_RETENTION']}")
