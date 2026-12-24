"""PRIVACY-01: delete personal data whose retention period has ended.

Runs daily. Each step stands alone: a failing step is reported and the others
still run. Output holds counts only, never names, addresses or content.
"""
from datetime import timedelta

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from apps.ai_core.conversations.service import purge_expired
from apps.ai_core.models import AIConversation


class Command(BaseCommand):
    help = "Delete expired trash conversations, old sign-in records and expired sessions"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only count, delete nothing")

    def handle(self, *args, **options):
        now, dry_run, failed = timezone.now(), options["dry_run"], []
        trash_before = now - timedelta(days=settings.VORNEQ_AI_CONVERSATION_TRASH_DAYS)
        records_before = now - timedelta(days=settings.VORNEQ_LOGIN_RECORD_DAYS)

        def conversations():
            if dry_run:
                return AIConversation.objects.filter(deleted_at__isnull=False, deleted_at__lt=trash_before).count()
            return purge_expired(now=now)

        def sign_in_records():
            total = 0
            for model in (AccessAttempt, AccessFailureLog, AccessLog):
                rows = model.objects.filter(attempt_time__lt=records_before)
                total += rows.count() if dry_run else rows.delete()[0]
            return total

        def sessions():
            rows = Session.objects.filter(expire_date__lt=now)
            return rows.count() if dry_run else rows.delete()[0]

        for step in (conversations, sign_in_records, sessions):
            try:
                self.stdout.write(f"PRIVACY_PURGE{'_DRY_RUN' if dry_run else ''} {step.__name__}={step()}")
            except DatabaseError:
                failed.append(step.__name__)
        if failed:
            raise CommandError(f"not completed: {', '.join(failed)}")
