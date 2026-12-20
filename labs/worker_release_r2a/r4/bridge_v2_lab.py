"""Disposable LAB adapter; no grants, no operational authority."""
from datetime import datetime, timezone
from signed_registration_v2 import verify_registration

def register_lab(payload, signature, keys, expected, *, attempt, registrar, authority):
    # Connections and authority are trusted coordinator dependencies.
    # Caller must own both transaction lifecycles; never auto-commit or retry.
    if attempt is registrar or attempt.autocommit or registrar.autocommit:
        raise ValueError("R4_TRANSACTION_CONTEXT")
    with attempt.cursor() as cur:
        cur.execute("SELECT pg_current_xact_id()::text, pg_backend_pid()")
        xid, pid = cur.fetchone()
    if expected.get("attempt_xid") != xid:
        raise ValueError("R4_ATTEMPT_XID")
    anchored = authority.read_current_identity()
    for field in ("database_identity", "epoch", "incarnation", "checkpoint"):
        if getattr(anchored, field) != expected.get(field):
            raise ValueError("R4_IDENTITY_HOLD")
    canonical = verify_registration(payload, signature, keys, expected, datetime.now(timezone.utc))
    with registrar.cursor() as cur:
        cur.execute("SELECT current_setting('vorneq.r4_disposable',true), current_setting('transaction_isolation'), pg_backend_pid()")
        disposable, isolation, registrar_pid = cur.fetchone()
        if disposable != "yes" or isolation != "read committed" or pid == registrar_pid:
            raise ValueError("R4_DISPOSABLE_ONLY")
        cur.execute("""SELECT r4_lab.register_fenced(
            ROW(%s,%s,%s::uuid,%s::uuid,%s,%s,%s,%s,%s,%s::xid8,%s,%s::timestamptz,%s::timestamptz)::r4_lab.authorization,
            %s::uuid,%s::bigint)""",
            tuple(payload[k] for k in ("auth_id","comment_id","operation_id","epoch","service","environment","candidate","evidence_digest","witness_digest","attempt_xid","database_identity","issued_at","expires_at","incarnation","checkpoint")))
    return canonical
