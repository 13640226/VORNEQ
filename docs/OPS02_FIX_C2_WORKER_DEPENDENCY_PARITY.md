# OPS-02 FIX-C2 ? Worker dependency parity

Baseline: b1b694718caebadcc161a3290706b4853a58f7db.

The dedicated Worker lock is for Linux x86_64, CPython 3.14.3 only.
All non-Babel CI package pins and their selected wheel hashes are preserved.
The complete OpenAI 3.49.0 closure is pinned; exact selected wheel hashes
are recorded in requirements-worker.lock. No source distributions permitted.
pip is the pinned container's venv bootstrap tool, not a runtime dependency.

Network-enabled acquisition downloads only wheels. Offline installation uses
--no-index, --require-hashes, --only-binary, a fresh virtual environment,
pip check and exact installed-set verification. CI runs in a digest-pinned
unprivileged network-none container with source and wheels read-only.
A tampered SDK wheel must be rejected by pip. Security Audit also checks
the Worker lock; this does not certify absence of all vulnerabilities.

Runtime startup verifies all lock versions, not hashes of installed files.
Hash verification happens at wheel acquisition and installation, not at every
poll. The dedicated build script is a candidate only, not selected in Render.
Existing Web build scripts are unchanged. The candidate Worker start command
must use .worker-venv/bin/python; require a fresh build directory (no reused
venv). A Render-native build does not itself enforce OS-level egress isolation;
the CI proof is separate. No migration, deployment, gate or ledger changes.

C3 owner-only Worker deployment governance, actual old-worker quiescence,
0007 guarded migration and full OPS-02 RETEST remain HOLD.

## Lock acquisition evidence

42 selected Linux amd64 wheels: 28 non-Babel base packages plus 14 SDK
packages (including OpenAI itself). Each wheel's SHA-256 was compared with
its non-yanked PyPI release file metadata, and every base wheel hash was
also checked against requirements-ci.lock. No source package was executed.
A hash proves correspondence to the selected bytes, not independent
publisher authenticity or freedom from malicious code.

The new worker-dependencies job is an additional CI job; the existing
branch ruleset is unchanged. Before an operational Worker release, its
successful result must be explicitly required by the C3 release gate.
