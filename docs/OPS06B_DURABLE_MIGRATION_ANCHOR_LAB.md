# OPS-06B1 — Durable multi-grant migration anchor (disposable lab)

Status: LAB candidate; hosted execution remains NO-GO.
Base: ec9a17efd3a1538aae9e1fbc15e1e3f8353c2352.
Related: OPS06A_RECEIPT_IN_TARGET_DB_ADR.md; PR #788 worker adapter.

## What changed

The earlier worker checkpoint contract admits only genesis, one reservation and
one completion, with a maximum of three records. It must not be reinitialized
per real migration authorization. The migration-specific delta uses the
existing canonical encoding, hash chain and Hold exception; it does not
replace or weaken the worker adapter. Two disposable SQLite journals emulate
separate witness and public anchor state. Ed25519 signs the exact manifest;
the reader pins the signer and genesis. All release/comment/target identifiers
are explicitly synthetic. No network, GitHub token, Render credential,
migration entry point or live authorization is accepted.

The manifest binds release, owner comment, target, source SHA, ordered plan
digest, backup digest and owner body digest. The lab tests binding structure,
not the authenticity or expiry of a real owner grant or backup: those remain
OPS-05E/live adapter prerequisites.

## State protocol

1. Read and verify full public history and expected head; compare against the
   witness under a serialized SQLite transaction. Refuse any divergence.
2. Append consumption at the witness first; enforce global uniqueness of both
   release and comment across targets. A pending outcome blocks new grants
   globally (conservative choice). An unconfirmed event blocks every advance.
3. CAS the public history using the same expected head and exact signed record.
4. Freshly read and compare both chains before updating the witness's local
   confirmed sequence. A crash or timeout before confirmation leaves a
   durable hold even when both signed histories happen to match.
5. The fixture accepts only explicitly synthetic terminal outcomes bound to
   the exact consumed manifest. A terminal CAS timeout cannot unblock the
   next grant. Neither a fresh identifier nor reopening the DB clears HOLD.
   There is no recovery, reset or retry API.

SQLite file reopening is exercised, not physical nonrollback persistence.
The local confirmation cursor is mutable SQLite metadata; it is not an
independent attestation. Privileged file modification and simultaneous
rollback of both journals are not solved. In production the witness needs
separately governed durable state, protected signing and authenticated
recovery. The history is capped at 1024 records in the fixture; exhaustion
holds rather than truncates. No claim of unbounded scalability.

## Tests

config/tests/test_ops06b_migration_anchor_lab.py covers:
multi-grant history, cross-target release/comment replay, unresolved outcomes,
manifest mismatch, timeouts before/after CAS and during terminal readback,
reopen, stale head, signer/genesis pin, rollback of either journal, missing
store, append-only enforcement, 12 competing reservations, hosted refusal,
and trust-domain separation. No production data. The existing required
offline CI runner includes this suite without removing existing controls.

## OPS-06B2 — outstanding operational prerequisites

- Independently governed dedicated anchor repository (not main or ordinary
  Gist), authenticated transport, exact real GitHub CAS, full policy
  observations and fresh readback; see PR #788 prerequisites. A fixture
  hash is NOT a Git commit SHA.
- Separate restricted writer, independent observer, pinned repository,
  genesis and signer, independently durable witness. No access grants or
  key provisioning until explicit owner approval.
- Authentic exact owner grant and backup provenance, expiry validation,
  manifest/plan verification and persistent target quarantine; signed
  outcome evidence from actual DDL/transaction inspection.
- Explicit authenticated manual reconciliation design for unknown outcomes,
  crash/power-loss and restore tests across independent trust domains.
- Fresh backup and app migration rehearsal on current release, real cutover
  barrier; separate shared-ledger review.

This is not an operational anchor. No live call, grant, key, repo, ACL,
service, deployment or migration is created. C02 hard stop and
LIVE_RELEASE_HOLD are unchanged.
