# FIX05C-R2-RETRY02 — independent synthetic LAB only

Authorized scope: experimental branch only, no merge, deploy, live migration,
production credentials, paid service or change to main. LIVE_RELEASE_HOLD = PRESERVED.

The two original trees are reconstructed from immutable public base
923addbd876516a6a224545601aa03d350896477 plus exact overlays. The original
1664/1665-entry SHA-256 manifests are included; every file and the exact
inventory must match before and after the LAB. The product files at the root
of this branch remain identical to main at the approved base. No laptop logs,
database dumps, credentials, or personal paths are included.

The pinned Python base and hash-locked dependencies are used to rebuild an
image on the standard hosted runner. Its identity is recorded; it is not
represented as the same image or hardware as the historical Windows LAB.
SQLite and disposable PostgreSQL 18.7 (fsync and synchronous_commit on)
run sequentially, with app limits 0.5 CPU, 512 MiB, no added swap, non-root,
no privileges, read-only source, and no external network during testing.
PG has 512 MiB and its own internal network; no published ports.

RAM gates: 12 consecutive samples >=1200 MiB, >=960 MiB before each run,
>=1280 MiB before PG plus app. Fail closed. Synthetic fixtures only.
The runner checks every test exit and verifies evidence after cleanup.
Known parent-only exception-normalization failures may allow a diagnostic
benchmark only when candidate and parent positive-path tests qualify; the
overall result stays HOLD. No test is silently waived.

The new harness fixes a None-digest test sentinel and rejects unchanged
negative fixtures. It does not raise application quota limits. Timed reads
do not enable SQL capture/profiling; profiling is separate. Exact stored
canonical bytes and digest are checked outside timed reads. Only fresh-process
cold and within-process warm samples are claimed. No historical performance
qualification or P95/P99 claim is made from the small samples.
