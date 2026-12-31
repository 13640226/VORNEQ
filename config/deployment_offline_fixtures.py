"""Synthetic enrollment and journal fixtures for the offline deployment tests. No real keys."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from scripts.deployment_enrollment_offline import RegistryFile, WitnessEnrollment, issue_registry

def raw(public_key):
    return public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)

def record(witness_key, **changes):
    fields = dict(witness_id="synthetic-witness", public_key=raw(witness_key.public_key()).hex(), key_epoch=1,
                  policy_epoch=1, journal_id="synthetic-journal", not_before=0, expires=10**6, status="ACTIVE")
    return WitnessEnrollment(**{**fields, **changes})

def load(root):
    """Journal arguments from the registry files in root, also used by crashed child processes."""
    root = Path(root)
    return {"enrollment": RegistryFile(root / "registry.json"),
            "enrollment_key": Ed25519PublicKey.from_public_bytes((root / "authority.pub").read_bytes())}

def enroll(root, *records, authority=None, version=1):
    authority = authority or Ed25519PrivateKey.generate()
    root = Path(root)
    (root / "registry.json").write_bytes(issue_registry(authority, version, records))
    (root / "authority.pub").write_bytes(raw(authority.public_key()))
    return load(root)

def open_marker(journal_path, attempt, scope, receipt):
    """Put one attempt with a dispatch marker into a journal without running a dispatch."""
    with closing(sqlite3.connect(journal_path)) as c, c:
        c.execute("INSERT INTO attempts VALUES (?,?,?,?,?,'DISPATCHING',?)",
                  (attempt, "nonce-" + attempt, scope["service"], json.dumps(scope, sort_keys=True), 100, receipt))
