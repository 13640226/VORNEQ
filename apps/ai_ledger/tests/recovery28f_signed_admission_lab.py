"""RECOVERY-29A / 28F-C1: disposable copy admission signature bridge only.

The existing B2 database issuer role trusts this bridge. This is not SQL
signature verification, remote observation authentication or runtime authority.
"""
import hashlib
import json
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from psycopg2.extras import Json

from apps.ai_ledger.tests import recovery28c_transfer_lab as t


DOMAIN = "vorneq.lab.recovery28f.copy-admission.v1"
FIELDS = {
    "domain", "key_id", "database_pair", "side", "operation", "grant",
    "attempt", "nonce", "writer_role", "pid", "xid", "body_sha256",
    "before_sha256", "issued_at", "expires_at",
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def key_id(public_key):
    raw = public_key.public_bytes(serialization.Encoding.Raw,
                                  serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def signing_bytes(envelope):
    return DOMAIN.encode("ascii") + b"\x00" + canonical(envelope)


def writer_identity(gate, writer):
    if gate.side != "destination":
        raise ValueError("COPY_DESTINATION_ONLY")
    session, role, pid, xid = t.query(
        writer, "SELECT session_user,current_user,pg_backend_pid(),pg_current_xact_id()::text"
    )[0]
    if session != gate.roles["writer"] or role != session:
        raise ValueError("WRITER_IDENTITY")
    return session, pid, xid


def prepare_envelope(gate, writer, body, public_key, *, issued_at=None):
    """LAB signing-side proposal; private key is held by the test signer."""
    t.process_guard()
    role, pid, xid = writer_identity(gate, writer)
    now = int(time.time()) if issued_at is None else issued_at
    return {
        "domain": DOMAIN, "key_id": key_id(public_key),
        "database_pair": gate.case.ids, "side": gate.side, "operation": "copy",
        "grant": str(uuid.uuid4()), "attempt": str(uuid.uuid4()), "nonce": str(uuid.uuid4()),
        "writer_role": role, "pid": pid, "xid": xid,
        "body_sha256": digest(body), "before_sha256": digest(gate.read("snapshot")),
        "issued_at": now, "expires_at": now + 60,
    }


def admit_copy(gate, writer, body, envelope, signature, pinned_public_key):
    """Verify an exact signed proposal before opening the scoped issuer connection."""
    t.process_guard()
    if type(envelope) is not dict or set(envelope) != FIELDS:
        raise ValueError("ENVELOPE_SHAPE")
    try:
        pinned_public_key.verify(signature, signing_bytes(envelope))
    except InvalidSignature as exc:
        raise ValueError("SIGNATURE_DENIED") from exc
    if envelope["domain"] != DOMAIN or envelope["key_id"] != key_id(pinned_public_key):
        raise ValueError("AUTHORITY_DOMAIN")
    for field in ("grant", "attempt", "nonce"):
        value = envelope[field]
        if type(value) is not str:
            raise ValueError("UUID_SHAPE")
        try:
            if str(uuid.UUID(value)) != value:
                raise ValueError("UUID_SHAPE")
        except ValueError as exc:
            raise ValueError("UUID_SHAPE") from exc
    now = int(time.time())
    issued, expires = envelope["issued_at"], envelope["expires_at"]
    if (type(issued) is not int or type(expires) is not int
            or not issued <= now < expires or not 0 < expires - issued <= 60):
        raise ValueError("EXPIRY_DENIED")
    role, pid, xid = writer_identity(gate, writer)
    before = gate.read("snapshot")
    expected = {
        "database_pair": gate.case.ids, "side": gate.side, "operation": "copy",
        "writer_role": role, "pid": pid, "xid": xid,
        "body_sha256": digest(body), "before_sha256": digest(before),
    }
    for field, value in expected.items():
        if canonical(envelope[field]) != canonical(value):
            raise ValueError("BINDING_DENIED:" + field)
    g, a, n = (envelope[field] for field in ("grant", "attempt", "nonce"))
    # SQL rechecks current snapshot under lock, identities, lifetime and one-time
    # state; the bridge does not replace those database-enforced checks.
    with closing(gate.open("issuer")) as connection, connection:
        accepted = t.scalar(connection, f"SELECT {gate.s}.issue(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                            [g, a, n, "copy", Json(body), Json(before), pid, xid,
                             datetime.fromtimestamp(expires, tz=timezone.utc)])
        if accepted is not True:
            raise ValueError("SQL_ADMISSION_DENIED")
    return g, a, n, "copy", body
