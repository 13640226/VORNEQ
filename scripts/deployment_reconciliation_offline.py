"""Synthetic-only R4/R5.1 model. No operational authority or network adapter."""
from dataclasses import dataclass
from threading import RLock
import re

@dataclass(frozen=True)
class Scope:
    repository: str
    environment: str
    service: str
    sha: str

@dataclass(frozen=True)
class Grant:
    id: str
    nonce: str
    scope: Scope
    expires: int
    owner: str

class Denied(Exception):
    pass

class Journal:
    """In-memory reference model; not durable or independently witnessed."""
    def __init__(self):
        self.lock = RLock()
        self.used = set()
        self.nonces = set()
        self.revoked = set()
        self.slots = {}
        self.rows = {}

    def reserve(self, grant, expected, now, *, fixture_verified=False, gates=False):
        with self.lock:
            if (fixture_verified is not True or gates is not True
                or grant.owner != "synthetic-owner" or grant.scope != expected
                or expected.repository != "synthetic-repo"
                or expected.environment not in ("staging", "production")
                or expected.service != "fake-" + expected.environment
                or not re.fullmatch(r"[0-9a-f]{40}", expected.sha)
                or not grant.id or not grant.nonce or now >= grant.expires
                or grant.id in self.used or grant.id in self.revoked
                or grant.nonce in self.nonces or expected.service in self.slots):
                raise Denied("admission denied")
            self.used.add(grant.id)
            self.nonces.add(grant.nonce)
            self.slots[expected.service] = grant.id
            self.rows[grant.id] = (expected, "RESERVED", None)

    def revoke(self, grant_id):
        with self.lock:
            self.revoked.add(grant_id)

    def dispatch(self, grant_id, provider, *, receipt, gates=False):
        with self.lock:
            scope, state, _ = self.rows[grant_id]
            if (state != "RESERVED" or grant_id in self.revoked
                or gates is not True or not receipt or type(provider) is not FakeProvider):
                raise Denied("dispatch denied")
            self.rows[grant_id] = (scope, "DISPATCHING", receipt)
            try:
                provider.submit(grant_id, scope, receipt)
            except Exception:
                self.rows[grant_id] = (scope, "UNKNOWN", receipt)
                return "UNKNOWN"
            self.rows[grant_id] = (scope, "PROVIDER_ACCEPTED", receipt)
            return "PROVIDER_ACCEPTED"

    def reconcile(self, grant_id, provider):
        with self.lock:
            scope, state, receipt = self.rows[grant_id]
            if type(provider) is not FakeProvider or state not in ("UNKNOWN", "PROVIDER_ACCEPTED", "DISPATCHING"):
                raise Denied("reconciliation denied")
            observed = provider.observe(grant_id)
            if observed is None:
                # R4 DGR-T16: a missing receipt blocks and preserves uncertainty; state is left
                # unchanged, so a late receipt can still be reconciled. Nothing is resubmitted.
                return "BLOCKED"
            if observed != (scope, receipt):
                # R4 DGR-T15: a conflicting deploy identity is BLOCKED; state is left unchanged.
                return "BLOCKED"
            self.rows[grant_id] = (scope, "VERIFIED", receipt)
            return "VERIFIED"

class FakeProvider:
    def __init__(self, timeout=False):
        self.timeout = timeout
        self.calls = 0
        self.records = {}

    def submit(self, grant_id, scope, receipt):
        self.calls += 1
        self.records[grant_id] = (scope, receipt)
        if self.timeout:
            raise TimeoutError("synthetic lost response")

    def observe(self, grant_id):
        return self.records.get(grant_id)
