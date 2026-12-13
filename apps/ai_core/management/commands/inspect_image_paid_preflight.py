"""Historical #661: configuration-only Staging paid-image report.

Live schema/ledger checks are deliberately delegated to the existing native
audit_runtime and dedicated worker preflight, not a second DB access path.
No SQL, cache, storage or provider I/O; no release or payment authorization.
"""
import json
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.management.commands.audit_runtime import identity
from apps.ai_core.image_generation import policy
from apps.ai_core.image_generation.storage import durable_storage_ready


def _check(fn):
    try:
        return bool(fn())
    except Exception:
        return False


def _positive_int(name, maximum=None):
    value = getattr(settings, name, None)
    return type(value) is int and value > 0 and (maximum is None or value <= maximum)


def _distinct_ledger_config():
    return policy.image_ledger_config().expected_db_name == "vorneq_ai_ledger"


def collect_image_paid_preflight(expected_sha=None):
    """Report only local predicates; never infer operational readiness."""
    report = {
        "mode": "CONFIGURATION_ONLY",
        "scope": "VORNEQ_STAGING_IMAGE_PAID",
        "checks": {},
        "db_result": "NOT_VERIFIED",
        "ledger_result": "NOT_VERIFIED",
        "worker_result": "NOT_VERIFIED",
        "external_release_evidence": "NOT_VERIFIED",
        "authorization": "NO_GO",
        "requires_external_verification": [
            "authenticated_live_schema_and_lease_readback",
            "dedicated_image_account_and_reservations",
            "backup_and_restore_freshness",
            "private_bucket_acl_and_signed_url_test",
            "independent_provider_spend_limit",
            "approved_price_and_worst_case_image_cost",
            "worker_service_isolation",
            "live_mock_e2e_after_migration",
            "fresh_owner_activation_authorization",
        ],
    }
    try:
        identity("staging", expected_sha, False)
    except CommandError:
        report["checks"]["staging_runtime_identity"] = False
        return report
    # Deliberately do not call dynamic release/worker predicates, which can
    # query GitHub or the ledger. A local pin is not evidence of owner issuance.
    follow = getattr(settings, "VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS", False) is True
    prepaid = _check(policy.prepaid_only_requested)
    report["checks"] = {
        "staging_runtime_identity": True,
        "follow_owner_deployments_configured": follow,
        "legacy_authorized_image_sha_matches": (
            getattr(settings, "VORNEQ_AI_IMAGE_AUTHORIZED_SHA", "") == expected_sha
        ),
        "owner_and_user_allowlist_configured": _check(lambda: (
            policy._OWNER.fullmatch(str(getattr(settings, "VORNEQ_AI_IMAGE_OWNER_AUTH", "")))
            and policy._ids()
        )),
        "private_storage_configured": _check(durable_storage_ready),
        "dedicated_image_key_present": bool(os.getenv("VORNEQ_OPENAI_IMAGE_API_KEY", "").strip()),
        "image_model_supported": _check(lambda: getattr(settings, "VORNEQ_AI_IMAGE_MODEL", "") in policy.MODELS),
        "provider_openai_selected": getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "") == "openai",
        "output_bound_set": _positive_int("VORNEQ_AI_IMAGE_OUTPUT_TOKENS_BOUND", 10_000_000),
        "prepaid_only_requested": prepaid,
        "daily_money_cap_configured": _positive_int("VORNEQ_AI_IMAGE_DAILY_CAP_MICROUSD"),
        "max_request_money_bound_configured": _check(lambda: policy.max_request_micro() is not None),
        "daily_request_cap_configured": _positive_int("VORNEQ_AI_IMAGE_DAILY_MAX_REQUESTS", 50),
        "global_request_cap_configured": _positive_int("VORNEQ_AI_IMAGE_GLOBAL_DAILY_MAX_REQUESTS", 500),
        "image_feature_currently_enabled": getattr(settings, "VORNEQ_AI_IMAGE_ENABLED", False) is True,
        "paid_calls_currently_enabled": getattr(settings, "VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED", False) is True,
        "paid_worker_currently_enabled": getattr(settings, "VORNEQ_AI_IMAGE_PAID_WORKER_ENABLED", False) is True,
        "emergency_stop_clear": getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", True) is False,
        "distinct_image_ledger_configured": _check(_distinct_ledger_config),
    }
    return report


class Command(BaseCommand):
    help = "Report local Staging paid-image configuration only; always NO_GO."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--expected-sha", required=True)

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(collect_image_paid_preflight(options["expected_sha"]),
                                     sort_keys=True, separators=(",", ":")))
