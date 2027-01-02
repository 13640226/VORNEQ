from django.core.exceptions import ValidationError
from django.db import router
from django.db.models import QuerySet

from .models import AuditEvent


EVENT_SCHEMAS = {
    "account.deletion.requested": {
        "required_keys": {"grace_days"},
        "allowed_keys": {"grace_days": int},
        "reason_codes": {"ACCOUNT_HOLDER"},
        "outcomes": {AuditEvent.Outcome.CHANGED},
    },
    "account.deletion.cancelled": {
        "required_keys": {"erased"},
        "allowed_keys": {"erased": bool},
        "reason_codes": {"ACCOUNT_REACTIVATED"},
        "outcomes": {AuditEvent.Outcome.REVOKED},
    },
    "account.deletion.completed": {
        "required_keys": {"erased"},
        "allowed_keys": {"erased": bool},
        "reason_codes": {"PERIOD_ENDED"},
        "outcomes": {AuditEvent.Outcome.SUCCEEDED},
    },
    "identity.provisioning.succeeded": {
        "required_keys": {"created"},
        "allowed_keys": {"created": bool},
        "reason_codes": {"VERIFIED_EMAIL"},
        "outcomes": {AuditEvent.Outcome.SUCCEEDED},
    },
    "identity.provisioning.denied": {
        "required_keys": {"created"},
        "allowed_keys": {"created": bool},
        "reason_codes": {"INELIGIBLE_ACCOUNT"},
        "outcomes": {AuditEvent.Outcome.DENIED},
    },
    "identity.provisioning.failed": {
        "required_keys": {"created"},
        "allowed_keys": {"created": bool},
        "reason_codes": {"PROVISIONING_ERROR"},
        "outcomes": {AuditEvent.Outcome.FAILED},
    },
    "verification.request.created": {
        "required_keys": {"new_state", "request_id"},
        "allowed_keys": {"new_state": str, "request_id": int},
        "reason_codes": {"REQUEST_CREATED"},
        "outcomes": {AuditEvent.Outcome.CREATED},
    },
    "verification.request.changed": {
        "required_keys": {"previous_state", "new_state", "request_id"},
        "allowed_keys": {
            "previous_state": str,
            "new_state": str,
            "request_id": int,
        },
        "reason_codes": {
            "REQUEST_STARTED",
            "REQUEST_COMPLETED",
            "REQUEST_CANCELLED",
            "REQUEST_FAILED",
        },
        "outcomes": {AuditEvent.Outcome.CHANGED},
    },
    "verification.result.recorded": {
        "required_keys": {"result_id", "request_id", "outcome"},
        "allowed_keys": {"result_id": int, "request_id": int, "outcome": str},
        "reason_codes": {"RESULT_RECORDED"},
        "outcomes": {AuditEvent.Outcome.SUCCEEDED},
    },
    "marketplace.product.published": {
        "required_keys": {"previous_state", "new_state", "review_id"},
        "allowed_keys": {
            "previous_state": str,
            "new_state": str,
            "review_id": int,
        },
        "reason_codes": {"PRODUCT_PUBLISHED"},
        "outcomes": {AuditEvent.Outcome.CHANGED},
    },
    "marketplace.product.unpublished": {
        "required_keys": {"previous_state", "new_state"},
        "allowed_keys": {"previous_state": str, "new_state": str},
        "reason_codes": {"PRODUCT_UNPUBLISHED", "PRODUCT_REJECTED", "PRODUCT_RESET"},
        "outcomes": {AuditEvent.Outcome.REVOKED},
    },
    "marketplace.release.created": {
        "required_keys": {"product_id", "number"},
        "allowed_keys": {"product_id": int, "number": int},
        "reason_codes": {"FILE_APPROVED", "HISTORICAL_FILE_UNVERIFIED"},
        "outcomes": {AuditEvent.Outcome.CREATED},
    },
    "marketplace.delivery.integrity_failed": {
        "required_keys": {"product_id", "number"},
        "allowed_keys": {"product_id": int, "number": int},
        "reason_codes": {"FILE_CHANGED"},
        "outcomes": {AuditEvent.Outcome.DENIED},
    },
    "marketplace.delivery.stopped": {
        "required_keys": {"product_id"},
        "allowed_keys": {"product_id": int},
        "reason_codes": {"HOLD_MODERATION", "HOLD_SECURITY", "HOLD_LEGAL"},
        "outcomes": {AuditEvent.Outcome.REVOKED},
    },
    "marketplace.delivery.restored": {
        "required_keys": {"product_id"},
        "allowed_keys": {"product_id": int},
        "reason_codes": {"HOLD_MODERATION", "HOLD_SECURITY", "HOLD_LEGAL"},
        "outcomes": {AuditEvent.Outcome.CHANGED},
    },
}

ACTOR_TYPES = {"user", "system"}
STRUCTURED_REFERENCE_KEYS = {"type", "identifier"}


def _validate_reference(value, *, label, actor=False):
    if not isinstance(value, dict) or set(value) != STRUCTURED_REFERENCE_KEYS:
        raise ValidationError(
            f"{label} must have exactly 'type' and 'identifier' keys."
        )
    if actor and value["type"] not in ACTOR_TYPES:
        raise ValidationError("Actor type must be 'user' or 'system'.")
    if not isinstance(value["type"], str) or not value["type"]:
        raise ValidationError(f"{label} type must be a non-empty string.")
    if not isinstance(value["identifier"], (str, int)):
        raise ValidationError(f"{label} identifier must be a string or integer.")


def record_audit_event(
    *,
    event_name,
    actor,
    target,
    outcome,
    metadata=None,
    reason_code="",
    correlation_id=None,
    retention_class=AuditEvent.RetentionClass.STANDARD,
):
    schema = EVENT_SCHEMAS.get(event_name)
    if schema is None:
        raise ValidationError(f"Unknown event_name: {event_name}")

    _validate_reference(actor, label="Actor", actor=True)
    _validate_reference(target, label="Target")

    if outcome not in schema["outcomes"]:
        raise ValidationError(f"Invalid outcome for {event_name}: {outcome}")
    if reason_code not in schema["reason_codes"]:
        raise ValidationError(f"Invalid reason_code for {event_name}: {reason_code}")

    metadata = {} if metadata is None else metadata
    if not isinstance(metadata, dict):
        raise ValidationError("Audit metadata must be an object.")

    allowed_keys = schema["allowed_keys"]
    if set(metadata) != schema["required_keys"]:
        raise ValidationError(
            f"Audit metadata keys for {event_name} must be exactly "
            f"{sorted(schema['required_keys'])}."
        )
    for key, value in metadata.items():
        expected_type = allowed_keys[key]
        if not isinstance(value, expected_type):
            raise ValidationError(
                f"Metadata key '{key}' expects {expected_type.__name__}."
            )

    event = AuditEvent(
        event_name=event_name,
        actor=actor,
        target=target,
        outcome=outcome,
        reason_code=reason_code,
        correlation_id=correlation_id,
        metadata=metadata,
        retention_class=retention_class,
    )
    event.full_clean()
    event.save()
    return event


def expire_audit_events(event_name, *, before, dry_run=False):
    """Hard deletion after the retention period (ADR-015, B.4); returns the number of events.

    The only way around the append-only guard. It works for one kind of event at a time and
    only for those whose schema says ``expires``; all others cannot be deleted here.
    """
    if not EVENT_SCHEMAS.get(event_name, {}).get("expires"):
        raise ValidationError(f"Events of this kind do not expire: {event_name}")
    due = QuerySet(AuditEvent, using=router.db_for_write(AuditEvent)).filter(event_name=event_name, timestamp__lt=before)
    return due.count() if dry_run else due.delete()[0]


# P0 local quarantine audit schemas. No production command is exposed.
for _suffix, _reason, _outcome in (
    ("registered", "SYNTHETIC_QUARANTINE", AuditEvent.Outcome.CHANGED),
    ("requested", "SYNTHETIC_QUARANTINE", AuditEvent.Outcome.CHANGED),
    ("precheck_passed", "SYNTHETIC_QUARANTINE", AuditEvent.Outcome.CHANGED),
    ("applied", "SYNTHETIC_QUARANTINE", AuditEvent.Outcome.CHANGED),
    ("verified", "SYNTHETIC_QUARANTINE", AuditEvent.Outcome.SUCCEEDED),
    ("revert_requested", "SYNTHETIC_REVERT", AuditEvent.Outcome.CHANGED),
    ("reverted", "SYNTHETIC_REVERT", AuditEvent.Outcome.CHANGED),
    ("revert_verified", "SYNTHETIC_REVERT", AuditEvent.Outcome.SUCCEEDED),
):
    EVENT_SCHEMAS["synthetic.quarantine." + _suffix] = {
        "required_keys": {
            "batch_id", "manifest_sha256", "row_count",
            "authorization_reference",
        },
        "allowed_keys": {
            "batch_id": str,
            "manifest_sha256": str,
            "row_count": int,
            "authorization_reference": str,
        },
        "reason_codes": {_reason},
        "outcomes": {_outcome},
    }

# One-time Marketplace fixture cleanup: append-only, exact metadata contract.
# This does not grant permission to execute the cleanup.
for _event, _outcome in (
    ("marketplace.synthetic_cleanup.started", AuditEvent.Outcome.CHANGED),
    ("marketplace.synthetic_cleanup.completed", AuditEvent.Outcome.SUCCEEDED),
):
    EVENT_SCHEMAS[_event] = {
        "required_keys": {
            "batch_id", "row_count", "id_set_sha256", "backup_sha256",
            "authorization_reference", "artifact_binding_count",
            "artifact_id", "linked_product_id", "runtime_sha",
        },
        "allowed_keys": {
            "batch_id": str,
            "row_count": int,
            "id_set_sha256": str,
            "backup_sha256": str,
            "authorization_reference": str,
            "artifact_binding_count": int,
            "artifact_id": str,
            "linked_product_id": int,
            "runtime_sha": str,
        },
        "reason_codes": {"OWNER_APPROVED_FIXTURE_CLEANUP"},
        "outcomes": {_outcome},
    }
