"""Memory audit on the existing append-only AuditEvent (apps.audit).

Audit rows carry identifiers (user id, record UUID) and fixed-schema metadata
only. These identifiers are personal data, not anonymous data; they never
contain memory content, tags, queries or source references. Callers write the
audit inside the SAME transaction as the data change: if the audit fails, the
change is rolled back (no unaudited memory is created).
"""
from apps.audit.models import AuditEvent
from apps.audit.services import EVENT_SCHEMAS, record_audit_event

_O = AuditEvent.Outcome
SCHEMAS = {
    "memory.record.created": ({"scope": str}, {"USER_CREATED"}, _O.CREATED),
    "memory.record.changed": ({"content_changed": bool}, {"USER_UPDATED", "USER_RESTORED"}, _O.CHANGED),
    "memory.record.deleted": ({"permanent": bool}, {"USER_TRASHED", "USER_PERMANENT_DELETE"}, _O.CHANGED),
    "memory.records.purged": ({"row_count": int}, {"EXPIRED", "TRASH_RETENTION", "USER_DELETE_ALL"},
                              _O.SUCCEEDED),
    "memory.consent.granted": ({"policy_version": int}, {"USER_GRANTED"}, _O.GRANTED),
    "memory.consent.revoked": ({"policy_version": int}, {"USER_REVOKED"}, _O.REVOKED),
    "memory.export.succeeded": ({"row_count": int}, {"USER_EXPORT"}, _O.SUCCEEDED),
}
for _name, (_keys, _reasons, _outcome) in SCHEMAS.items():
    EVENT_SCHEMAS[_name] = {"required_keys": set(_keys), "allowed_keys": dict(_keys),
                            "reason_codes": set(_reasons), "outcomes": {_outcome}}


def user_ref(user_pk):
    return {"type": "user", "identifier": int(user_pk)}


def record(event_name, *, actor, target, reason, **metadata):
    return record_audit_event(event_name=event_name, actor=actor, target=target,
                              outcome=SCHEMAS[event_name][2], reason_code=reason, metadata=metadata)


def memory_ref(record_id):
    return {"type": "memory_record", "identifier": str(record_id)}
