# R4 P0-A01 — Native single-slot finding

Candidate: f3e2552de81fc37b1d67f29d7d4823342eca0ac5
Run: 50561001411; failed job: 156011312960.
12/13 jobs succeeded, including positive control and all eleven historical scenarios.
Explicit comment identities resolved the prior duplicate owner_comment_id failure. The second registration now fails with UniqueViolation on r3c_single_slot (epoch_id, service_key, environment). Admission was not reached. This is registration-level fencing evidence only, not barrier-specific admission denial.

Do not drop or bypass the unique constraint to obtain a green test. Design a separate synthetic multi-authorization contract with explicit epoch/slot lifecycle, atomic admission fencing, receipt retention, and release/re-admission semantics before changing the schema. P0-A01 remains NOT QUALIFIED.

LIVE_RELEASE_HOLD = PRESERVED
FINANCIAL_OPERATIONAL_HOLD = PRESERVED
RELEASE_GATE = NO_GO
