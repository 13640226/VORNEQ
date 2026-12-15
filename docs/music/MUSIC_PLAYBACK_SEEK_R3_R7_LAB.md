# SEEK-01B-A-R3-R7 — canonical host authority / browser preflight

Parent f79c9e3c790ce1d2362a8f700afc1e138d001664. Isolated LAB only.
LIVE_RELEASE_HOLD = PRESERVED. No product integration or workflow change.

R7 standalone host prototype replaces caller-selected limits with a single
canonical ASCII manifest and externally approved SHA-256 pin. A private
0700 directory, 0400 manifest and pre-created 0600 slot inodes are required.
Python os.register_at_fork coordinates fd creation and closure; the child
closes inherited copies without unlocking the parent's file description.
Tests cover configuration mismatch, mutation, independent process crash,
and live child during parent release. The original R5 implementation and
tests remain unchanged as historical evidence.

Trust limitations: same trusted UID, same local filesystem and independently
provisioned root/pin; no hostile same-UID mutation, slot inode replacement,
native forks bypassing Python callbacks, live configuration reload, or
cross-host guarantee. Do not deploy or wire into HTTP before qualification.

Browser preflight is a separate executable (not normal test discovery):
python -m qualification.music_seek_r3_r7.browser_preflight
Requires exact dedicated synthetic DB URLs for default and ledger, PG18.7,
independent cluster identity, durability settings and approved browser
version/binary hash. It does NOT provision, launch the browser, validate
the entire browser distribution, or establish network isolation. Provisioner
must independently enforce isolated network and verify full wheel and browser
distribution before using R5 browser harness. Both base databases and
synthetic role must already exist. No live credentials. No browser PASS
claimed. No external downloads performed.

All new tests pending existing test/** CI. No merge/deploy/migration.
