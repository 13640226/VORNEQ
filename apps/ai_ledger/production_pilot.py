"""Opt-in bounded production text pilot; no new database or live grant issuer.

The existing reservation UUID is the durable one-use receipt. The caller must
check the grant and consume the receipt inside the account-lock transaction.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from django.conf import settings

ENV = "VORNEQ_AI_PRODUCTION_BOUNDED_PILOT"
_FIELDS = {"grant_id", "owner_auth", "sha", "actor_id", "model",
           "max_reserve_micro", "max_output_tokens", "payload_sha256", "expires_utc"}


def payload_digest(instructions, payload):
    # Unambiguous UTF-8 framing; binds the complete input, including history.
    body = json.dumps([instructions, payload], ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def configured():
    return ENV in os.environ


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate pilot field")
        result[key] = value
    return result


@dataclass(frozen=True)
class Pilot:
    grant_id: str
    owner_auth: str
    sha: str
    actor_id: int
    model: str
    max_reserve_micro: int
    max_output_tokens: int
    payload_sha256: str
    expires_utc: datetime

    @property
    def receipt_id(self):
        # Independent of actor, SHA, account and mutable cap. Reconfiguring the
        # same grant cannot create a fresh receipt in the same ledger database.
        return uuid.uuid5(uuid.NAMESPACE_URL, "vorneq:production-chat-pilot:" + self.grant_id)

    def verify(self, *, git_sha, actor_id, model, amount, max_output_tokens, payload_sha256):
        if (datetime.now(timezone.utc) >= self.expires_utc
                or self.sha != git_sha
                or self.owner_auth != getattr(settings, "VORNEQ_AI_PRODUCTION_OWNER_AUTH", None)
                or getattr(settings, "VORNEQ_AI_PRODUCTION_ACTOR_POLICY", None) != "allowlist"
                or getattr(settings, "VORNEQ_AI_PRODUCTION_ALLOWED_USER_IDS", None) != str(self.actor_id)
                or self.actor_id != actor_id or self.model != model
                or amount > self.max_reserve_micro
                or max_output_tokens > self.max_output_tokens
                or self.payload_sha256 != payload_sha256):
            raise ValueError("production pilot scope or ceiling mismatch")


def read_pilot():
    """Absent means legacy behavior. Present-but-invalid never means OFF."""
    raw = os.environ.get(ENV)
    if raw is None:
        return None
    if not raw or len(raw) > 2048:
        raise ValueError("invalid pilot configuration")
    data = json.loads(raw, object_pairs_hook=_unique_pairs)
    if not isinstance(data, dict) or set(data) != _FIELDS:
        raise ValueError("invalid pilot fields")
    for key, pattern in {
        "grant_id": r"[A-Z0-9-]{12,100}",
        "owner_auth": r"OWNER-AUTH-AI-PRODUCTION-[A-Z0-9-]{6,100}",
        "sha": r"[0-9a-f]{40}",
        "model": r"[a-zA-Z0-9._-]{1,100}",
        "payload_sha256": r"[0-9a-f]{64}",
        "expires_utc": r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
    }.items():
        if not isinstance(data[key], str) or not re.fullmatch(pattern, data[key]):
            raise ValueError("invalid pilot field")
    for key, upper in (("actor_id", 10**12 - 1), ("max_reserve_micro", 2**63 - 1),
                       ("max_output_tokens", 10**7)):
        if type(data[key]) is not int or not 1 <= data[key] <= upper:
            raise ValueError("invalid pilot numeric bound")
    data["expires_utc"] = datetime.strptime(data["expires_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc)
    return Pilot(**data)
