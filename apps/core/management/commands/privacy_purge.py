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
from apps.core.account_deletion import due_account_ids, erase_research_leftovers, purge_due_accounts
from apps.memory import services as memory_services
from apps.research import audit as research_audit, services as research_services
from config.health import release_identifier


class Command(BaseCommand):
    help = "Delete expired trash conversations, memories and research projects, old sign-in records, expired sessions and closed accounts"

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

        def memories():
            # PRIV-03: independent of the memory switch, like every other step.
            return sum(memory_services.purge(now=now, dry_run=dry_run).values())

        def research_projects():
            if not research_services.tables_exist():
                self.stdout.write("PRIVACY_PURGE research_tables=missing")
            return research_services.purge_expired(now=now, dry_run=dry_run)

        def research_leftovers():
            return erase_research_leftovers(dry_run=dry_run)

        def research_without_owner():
            return research_services.trash_ownerless(now=now, dry_run=dry_run)

        def research_audit_events():
            return research_audit.expire(now=now, dry_run=dry_run)

        def sign_in_records():
            total = 0
            for model in (AccessAttempt, AccessFailureLog, AccessLog):
                rows = model.objects.filter(attempt_time__lt=records_before)
                total += rows.count() if dry_run else rows.delete()[0]
            return total

        def sessions():
            rows = Session.objects.filter(expire_date__lt=now)
            return rows.count() if dry_run else rows.delete()[0]

        def accounts():
            if dry_run:
                return len(due_account_ids(now))
            erased, held, not_done = purge_due_accounts(now)
            if held:
                self.stdout.write(f"PRIVACY_PURGE accounts_held={held}")
            if not_done:
                failed.append("accounts")
            return erased

        # DEP-02: the cron job is deployed separately; its log shows which code ran.
        self.stdout.write(f"PRIVACY_PURGE release={release_identifier()}")
        for step in (conversations, memories, research_projects, research_leftovers, research_without_owner,
                     research_audit_events, sign_in_records, sessions, accounts):
            try:
                self.stdout.write(f"PRIVACY_PURGE{'_DRY_RUN' if dry_run else ''} {step.__name__}={step()}")
            except DatabaseError:
                failed.append(step.__name__)
        if failed:
            raise CommandError(f"not completed: {', '.join(failed)}")
