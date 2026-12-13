"""ADR-022 rollback admission. No production rollback authority is qualified.

The former ID-only posting implementation is a historical test fixture only.
Neither planning nor confirmed booking can fall back to that implementation.
"""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from apps.ai_ledger import router
from apps.ai_ledger.durable_transfer import TransferHold
from apps.ai_ledger.durable_rollback import run_rollback, validate_rollback
from apps.ai_ledger.management.commands.ledger_reconciliation_report import ENVIRONMENTS


class Command(BaseCommand):
    help = "Plan or book an exact, durable financial rollback (qualified authority required)."

    def add_arguments(self, parser):
        parser.add_argument("--environment", required=True, choices=ENVIRONMENTS)
        parser.add_argument("--source-ledger-id", required=True)
        parser.add_argument("--local-ledger-id", required=True)
        parser.add_argument("--cutover-id", required=True, help="audit label only")
        parser.add_argument("--transfer-id", help="original durable transfer UUID")
        parser.add_argument("--confirm", action="store_true")

    def durable_authority(self, request):
        raise CommandError("HOLD_DURABLE_ROLLBACK_AUTHORITY_NOT_QUALIFIED")

    def handle(self, *args, **o):
        if router.LEDGER_ALIAS != "default":
            raise CommandError("HOLD_NOT_LOCAL_MODE")
        if router.SHARED_ALIAS not in connections.databases:
            raise CommandError("HOLD_SOURCE_LEDGER_NOT_CONFIGURED")
        cutover = o["cutover_id"]
        if not cutover.isascii() or not cutover.replace("-", "").isalnum() or len(cutover) > 64:
            raise CommandError("HOLD_INVALID_CUTOVER_ID")
        if not o.get("transfer_id"):
            raise CommandError("HOLD_DURABLE_TRANSFER_ID_REQUIRED")
        request = dict(transfer=o["transfer_id"], source=o["source_ledger_id"],
                       destination=o["local_ledger_id"], environment=o["environment"])
        try:
            validate_rollback(request)
            with self.durable_authority(request) as (src, dst, backend):
                result = run_rollback(src, dst, request, backend, o["confirm"])
        except TransferHold as exc:
            raise CommandError("HOLD " + str(exc)) from None
        except CommandError:
            raise
        except Exception:
            raise CommandError("HOLD_DURABLE_ROLLBACK_INDETERMINATE") from None
        self.stdout.write("LEDGER_ROLLBACK_FROZEN " + json.dumps(result, sort_keys=True))
