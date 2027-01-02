"""AR-12: every deletion of a research project leaves one event in the append-only AuditEvent.

An event holds the id of the project, the time, the kind of deletion and a fixed reason.
It never holds what a person wrote, which objects were linked or whose project it was.
It is written in the transaction of the deletion: both happen, or neither does.
"""
from apps.audit.models import AuditEvent
from apps.audit.services import EVENT_SCHEMAS, record_audit_event

EVENT = "research.project.deleted"

# reason: (who did it, deleted for good)
OWNER_TRASHED, OWNERLESS = "OWNER_TRASHED", "ACCOUNT_MISSING"
TRASH_EXPIRED, ACCOUNT_ERASED, ACCOUNT_LEFTOVER = "TRASH_EXPIRED", "ACCOUNT_ERASED", "ACCOUNT_LEFTOVER"
_REASONS = {
    OWNER_TRASHED: ("owner", False),
    OWNERLESS: ("privacy_purge", False),
    TRASH_EXPIRED: ("privacy_purge", True),
    ACCOUNT_ERASED: ("account_deletion", True),
    ACCOUNT_LEFTOVER: ("privacy_purge", True),
}

EVENT_SCHEMAS[EVENT] = {
    "required_keys": {"permanent"}, "allowed_keys": {"permanent": bool},
    "reason_codes": set(_REASONS), "outcomes": {AuditEvent.Outcome.SUCCEEDED},
}


def record_deletion(project_ids, reason):
    actor, permanent = _REASONS[reason]
    for project_id in project_ids:
        record_audit_event(
            event_name=EVENT, outcome=AuditEvent.Outcome.SUCCEEDED, reason_code=reason,
            # "owner" on purpose, not the account: who it was is not needed here.
            actor={"type": "user" if actor == "owner" else "system", "identifier": actor},
            target={"type": "ResearchProject", "identifier": str(project_id)},
            metadata={"permanent": permanent})
