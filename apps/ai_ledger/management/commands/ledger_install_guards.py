"""Financial ACL installation is denied until the independent authority qualifies.

The former broad application-write installer is retained only in test fixtures.
A runtime flag, owner-role name or dry-run cannot authorize that policy.
"""
from django.core.management.base import BaseCommand, CommandError

from apps.ai_ledger.router import LEDGER_ALIAS


class Command(BaseCommand):
    help = "Financial ACL installation (qualified authority required)."

    def add_arguments(self, parser):
        parser.add_argument("--owner-role", default="vorneq_ledger_owner")
        parser.add_argument("--app-role")
        parser.add_argument("--database", default=LEDGER_ALIAS)
        parser.add_argument("--triggers-only", action="store_true")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        raise CommandError("HOLD_INDEPENDENT_FINANCIAL_ACL_NOT_QUALIFIED")
