"""Disposable signed COPY observation: not an independent operational witness."""
import time
import uuid
from contextlib import closing

from cryptography.exceptions import InvalidSignature

from apps.ai_ledger.tests import recovery28c_transfer_lab as t
from apps.ai_ledger.tests.recovery28f_signed_admission_lab import canonical, digest, key_id

DOMAIN = "vorneq.lab.recovery28f.copy-observation.v1"
FIELDS = {
    "domain", "key_id", "database_pair", "challenge", "grant", "attempt",
    "nonce", "operation", "body_sha256", "receipt_sha256", "snapshot_sha256",
    "observed_at", "expires_at",
}


def signing_bytes(envelope):
    return DOMAIN.encode("ascii") + b"\x00" + canonical(envelope)


def check_challenge(challenge):
    if type(challenge) is not str:
        raise ValueError("CHALLENGE_SHAPE")
    try:
        if str(uuid.UUID(challenge)) != challenge:
            raise ValueError("CHALLENGE_SHAPE")
    except ValueError as exc:
        raise ValueError("CHALLENGE_SHAPE") from exc


def committed_copy(gate, grant):
    """Read receipt and state at one statement snapshot through the observer role."""
    t.process_guard()
    if gate.side != "destination":
        raise ValueError("OBSERVATION_DESTINATION_ONLY")
    g, a, n, op, body = grant
    if op != "copy":
        raise ValueError("OBSERVATION_OPERATION")
    with closing(gate.open("observer")) as conn, conn:
        conn.set_session(isolation_level="REPEATABLE READ", readonly=True)
        session, role = t.query(conn, "SELECT session_user,current_user")[0]
        if session != gate.roles["observer"] or role != session:
            raise ValueError("OBSERVER_IDENTITY")
        rows, snapshot = t.query(
            conn, f"SELECT {gate.s}.inspect(),{gate.s}.snapshot()"
        )[0]
    matches = [row for row in rows if row["grant_id"] == g]
    if len(matches) != 1 or matches[0]["receipt"] is None:
        raise ValueError("WAIT_EVIDENCE")
    row = matches[0]
    receipt = row["receipt"]
    expected = {"grant": g, "attempt": a, "nonce": n, "operation": op, "body": body}
    if any(canonical(receipt.get(k)) != canonical(v) for k, v in expected.items()):
        raise ValueError("RECEIPT_BINDING")
    if row["attempt"] != a or row["nonce"] != n or row["operation"] != op:
        raise ValueError("ADMISSION_BINDING")
    if canonical(receipt["after"]) != canonical(snapshot):
        raise ValueError("OBSERVATION_DRIFT")
    return receipt, snapshot


def observe(gate, grant, challenge, private_key):
    check_challenge(challenge)
    receipt, snapshot = committed_copy(gate, grant)
    g, a, n, op, body = grant
    now = int(time.time())
    envelope = {
        "domain": DOMAIN, "key_id": key_id(private_key.public_key()),
        "database_pair": gate.case.ids, "challenge": challenge,
        "grant": g, "attempt": a, "nonce": n, "operation": op,
        "body_sha256": digest(body), "receipt_sha256": digest(receipt),
        "snapshot_sha256": digest(snapshot), "observed_at": now, "expires_at": now + 30,
    }
    return envelope, private_key.sign(signing_bytes(envelope))


def verify(gate, grant, challenge, envelope, signature, pinned_public_key):
    check_challenge(challenge)
    if type(envelope) is not dict or set(envelope) != FIELDS:
        raise ValueError("OBSERVATION_SHAPE")
    try:
        pinned_public_key.verify(signature, signing_bytes(envelope))
    except InvalidSignature as exc:
        raise ValueError("OBSERVATION_SIGNATURE") from exc
    if envelope["domain"] != DOMAIN or envelope["key_id"] != key_id(pinned_public_key):
        raise ValueError("OBSERVATION_AUTHORITY")
    issued, expiry = envelope["observed_at"], envelope["expires_at"]
    now = int(time.time())
    if (type(issued) is not int or type(expiry) is not int
            or not issued <= now < expiry or not 0 < expiry - issued <= 30):
        raise ValueError("OBSERVATION_EXPIRY")
    g, a, n, op, body = grant
    expected = {
        "database_pair": gate.case.ids, "challenge": challenge, "grant": g,
        "attempt": a, "nonce": n, "operation": op, "body_sha256": digest(body),
    }
    for k, v in expected.items():
        if canonical(envelope[k]) != canonical(v):
            raise ValueError("OBSERVATION_BINDING:" + k)
    receipt, snapshot = committed_copy(gate, grant)
    if (envelope["receipt_sha256"] != digest(receipt)
            or envelope["snapshot_sha256"] != digest(snapshot)):
        raise ValueError("OBSERVATION_STATE")
    return receipt
