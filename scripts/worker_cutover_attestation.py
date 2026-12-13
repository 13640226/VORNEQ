"""Synthetic-only authenticated observation format for the C3 integration lab.

HMAC keys are injected independently for the supervisor and GitHub observer.
No key loading from environment, network endpoint, or live signing capability.
A valid MAC authenticates the lab observer, not the truth of Render state.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass

from scripts.worker_release_governance import Hold, DIGEST

AUDIENCE = "VORNEQ-C3-DISPOSABLE-LAB-V1"
SUPERVISOR = "lab-supervisor"
GITHUB = "lab-github-observer"
KINDS = {SUPERVISOR: {"cutover", "exit"}, GITHUB: {"github"}}


def canonical(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                          allow_nan=False).encode("ascii")
    except (TypeError, ValueError, UnicodeError):
        raise Hold("LAB_ATTESTATION_ENCODING_REFUSED") from None


@dataclass(frozen=True)
class Envelope:
    body: bytes
    mac: str


def _check_key(key):
    if not isinstance(key, bytes) or len(key) < 32:
        raise Hold("LAB_TRUST_KEY_REFUSED")


def seal_lab(key, issuer, kind, payload):
    """Only for synthetic observers in the isolated lab."""
    _check_key(key)
    if issuer not in KINDS or kind not in KINDS[issuer]:
        raise Hold("LAB_ATTESTATION_DOMAIN_REFUSED")
    body = canonical({"audience": AUDIENCE, "issuer": issuer, "kind": kind, "payload": payload})
    if len(body) > 262144:
        raise Hold("LAB_ATTESTATION_TOO_LARGE")
    return Envelope(body, hmac.new(key, body, hashlib.sha256).hexdigest())


class LabTrust:
    def __init__(self, supervisor_key, github_key):
        _check_key(supervisor_key)
        _check_key(github_key)
        if hmac.compare_digest(supervisor_key, github_key):
            raise Hold("LAB_TRUST_DOMAINS_NOT_INDEPENDENT")
        self._keys = {SUPERVISOR: supervisor_key, GITHUB: github_key}

    def open(self, envelope, issuer, kind):
        if issuer not in KINDS or kind not in KINDS[issuer]:
            raise Hold("LAB_ATTESTATION_DOMAIN_REFUSED")
        if (not isinstance(envelope, Envelope) or type(envelope.body) is not bytes
                or len(envelope.body) > 262144 or not isinstance(envelope.mac, str)
                or not DIGEST.fullmatch(envelope.mac)):
            raise Hold("LAB_ATTESTATION_MALFORMED")
        wanted = hmac.new(self._keys[issuer], envelope.body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(wanted, envelope.mac):
            raise Hold("LAB_ATTESTATION_SIGNATURE_INVALID")
        try:
            obj = json.loads(envelope.body)
            if (not isinstance(obj, dict) or set(obj) != {"audience", "issuer", "kind", "payload"}
                    or obj["audience"] != AUDIENCE or obj["issuer"] != issuer or obj["kind"] != kind
                    or not isinstance(obj["payload"], dict) or canonical(obj) != envelope.body):
                raise ValueError
        except (ValueError, TypeError, UnicodeError):
            raise Hold("LAB_ATTESTATION_DOMAIN_REFUSED") from None
        return obj["payload"]
