"""Read-only, fail-closed startup checks for the dedicated Staging image worker."""
import os
import re
import sys
import uuid
from importlib.metadata import version
from pathlib import Path

import django
from django.conf import settings
from django.core.management.base import CommandError

from apps.core.management.commands.audit_runtime import readonly, migrations
from .storage import durable_storage_ready
from .worker_dependency_lock import read_worker_lock

SERVICE = "srv-dc0gruuk1f9s739482p0"
TARGET = ("ai_core", "0007_image_job_lease_recovery")
LEDGER_TARGET = ("ai_ledger", "0002_productionimageusage")
FIELDS = {
    ("worker_id", "character varying", "NO", 64),
    ("fencing_token", "bigint", "NO", None),
    ("ledger_state", "character varying", "NO", 16),
    *((name, "timestamp with time zone", "YES", None)
      for name in ("lease_until", "heartbeat_at", "claimed_at", "dispatch_intent_at")),
}
CONSTRAINTS = {"ai_image_ledger_state_valid", "ai_image_running_has_lease"}
SHA = re.compile(r"[0-9a-f]{40}")


def hosted_loop():
    return bool(os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID")
                or os.getenv("RENDER_GIT_COMMIT")
                or getattr(settings, "VORNEQ_ENV", "") in ("staging", "production"))


def dedicated_service():
    # One-shot commands in the dedicated Worker must not bypass preflight.
    return os.getenv("RENDER_SERVICE_ID") == SERVICE


def check_identity(expected_sha):
    if (getattr(settings, "VORNEQ_ENV", "") != "staging"
            or settings.DEBUG is not False
            or os.getenv("RENDER_SERVICE_ID") != SERVICE
            or getattr(settings, "VORNEQ_AI_IMAGE_WORKER_SERVICE_ID", "") != SERVICE
            or not isinstance(expected_sha, str) or not SHA.fullmatch(expected_sha)
            or os.getenv("RENDER_GIT_COMMIT") != expected_sha):
        raise CommandError("IMAGE_WORKER_IDENTITY_REFUSED")


def release_hold_active():
    """True unless the owner explicitly enabled hosted job processing (WP-01A).

    Liveness and processing authorization are separate:

    * Liveness (loop + heartbeat) needs no authorization.
    * Claiming a job requires ALL of:
      1. this owner switch (default closed);
      2. the startup ``preflight``, which still binds the process to the
         owner-set ``VORNEQ_IMAGE_WORKER_RELEASE_SHA == RENDER_GIT_COMMIT``
         and checks schema, PostgreSQL 18, lease schema, no legacy RUNNING
         job and ledger independence (a failed preflight exits non-zero);
      3. the per-poll ``cutover_barrier_clear`` (no legacy RUNNING job);
      4. the existing worker/paid gates and, for paid jobs, the ledger's own
         worker-client check (paid grant, service ID, authorized SHA).

    The switch therefore lifts only the former *unconditional* hold; it does
    not bypass admission or the trusted cutover binding.
    """
    return getattr(settings, "VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED", False) is not True


def cutover_barrier_clear():
    """Per-poll barrier: no job still RUNNING under the pre-lease (legacy) protocol."""
    from apps.ai_core.models import AIImageJob as J
    return not J.objects.filter(status=J.STATUS_RUNNING, fencing_token=0).exists()


def require_live_release():
    """One-shot commands in the dedicated Worker still refuse while the hold is active."""
    if release_hold_active():
        raise CommandError("IMAGE_WORKER_RELEASE_GOVERNANCE_HOLD")


def check_dependencies():
    # Version checks at startup are not an attestation of installed file hashes.
    if sys.version_info[:3] != (3, 14, 3) or django.get_version() != "5.2.19":
        raise CommandError("IMAGE_WORKER_RUNTIME_VERSION_MISMATCH")
    try:
        pins = read_worker_lock(Path(settings.BASE_DIR) / "requirements-worker.lock")
        if pins.get("openai", (None,))[0] != "3.49.0":
            raise ValueError("SDK pin mismatch")
        if any(version(name) != wanted for name, (wanted, _) in pins.items()):
            raise ValueError("installed dependency drift")
    except Exception:
        raise CommandError("IMAGE_WORKER_DEPENDENCY_DRIFT") from None


def check_migrations(conn, target):
    from django.db.migrations.loader import MigrationLoader
    loader = MigrationLoader(conn)
    loader.check_consistent_history(conn)
    status = migrations(conn)
    if (status["pending_count"] or status["conflict_count"]
            or target not in loader.applied_migrations
            or set(loader.applied_migrations) - set(loader.graph.nodes)):
        raise CommandError("IMAGE_WORKER_SCHEMA_PENDING")


def check_application():
    from apps.ai_core.models import AIImageJob as J
    with readonly("default", "staging", False) as conn:
        check_migrations(conn, TARGET)
        with conn.cursor() as cur:
            cur.execute("SELECT current_setting('server_version_num')::integer / 10000")
            if cur.fetchone()[0] != 18:
                raise CommandError("IMAGE_WORKER_POSTGRES_VERSION_MISMATCH")
            cur.execute("SELECT column_name, data_type, is_nullable, character_maximum_length "
                        "FROM information_schema.columns "
                        "WHERE table_schema='public' AND table_name='ai_core_aiimagejob'")
            if not FIELDS.issubset(set(cur.fetchall())):
                raise CommandError("IMAGE_WORKER_LEASE_SCHEMA_MISSING")
            cur.execute("SELECT conname FROM pg_constraint WHERE "
                        "conrelid=to_regclass('public.ai_core_aiimagejob') AND convalidated")
            if not CONSTRAINTS.issubset({row[0] for row in cur.fetchall()}):
                raise CommandError("IMAGE_WORKER_LEASE_CONSTRAINT_MISSING")
            cur.execute("SELECT EXISTS (SELECT 1 FROM pg_index i JOIN pg_class c "
                        "ON c.oid=i.indexrelid WHERE i.indrelid="
                        "to_regclass('public.ai_core_aiimagejob') AND i.indisvalid "
                        "AND c.relname='ai_image_lease_idx')")
            if not cur.fetchone()[0]:
                raise CommandError("IMAGE_WORKER_LEASE_INDEX_MISSING")
        if J.objects.filter(status=J.STATUS_RUNNING, fencing_token=0).exists():
            raise CommandError("IMAGE_WORKER_LEGACY_RUNNING_HOLD")


def check_ledger():
    from apps.ai_ledger.models import BudgetAccount
    try:
        account = uuid.UUID(str(settings.VORNEQ_AI_IMAGE_LEDGER_ID))
        chat = uuid.UUID(str(settings.VORNEQ_AI_LEDGER_ID))
    except (AttributeError, ValueError, TypeError):
        raise CommandError("IMAGE_WORKER_LEDGER_ID_REFUSED") from None
    if account == chat:
        raise CommandError("IMAGE_WORKER_LEDGER_NOT_INDEPENDENT")
    with readonly("ai_ledger", "staging", False) as conn:
        check_migrations(conn, LEDGER_TARGET)
        if not BudgetAccount.objects.using("ai_ledger").filter(
                ledger_id=account, allowed_environments="staging",
                emergency_stop=False).exists():
            raise CommandError("IMAGE_WORKER_LEDGER_ACCOUNT_HOLD")


def preflight(expected_sha):
    """No provider, storage network call, reservation, migration or writes."""
    check_identity(expected_sha)
    try:
        check_dependencies()
        check_application()
        if not durable_storage_ready():
            raise CommandError("IMAGE_WORKER_STORAGE_CONFIG_REFUSED")
        # Always verify the independent account for an open paid worker;
        # mock-only operation does not require a paid account.
        paid = (getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "") == "openai"
                or getattr(settings, "VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED", False))
        if paid:
            check_ledger()
    except CommandError:
        raise
    except Exception:
        raise CommandError("IMAGE_WORKER_PREFLIGHT_UNVERIFIED") from None
    return {"schema": "PASS", "runtime_pins": "PASS",
            "ledger": "PASS" if paid else "NOT_REQUIRED_MOCK",
            "storage": "CONFIG_ONLY", "process_health": "NOT_VERIFIED",
            "sdk_transitive_parity": "VERSION_PINS_ONLY", "hash_install_proof": "NOT_VERIFIED",
            "old_process_quiescence": "NOT_VERIFIED"}
