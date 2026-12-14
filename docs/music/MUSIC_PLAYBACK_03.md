# MUSIC-PLAYBACK-03 — phased native music intake and persistent audio

Baseline main aa73f28a9ec55e8fd617cd4ec43202a3bb2b2290; tree 3923aacf98b20d29b292104b282cbf5c8cf33e28.

03A: pure read-only canonical PCM WAV admission, 180 s maximum, 64 MiB ceiling, PCM 16/24-bit 44.1/48 kHz mono/stereo; strict RIFF sizes, frame math, exact SHA-256 and 64 KiB reads. This module is NOT connected to HTTP or persistence. It deliberately refuses additional chunks, compressed codecs, RF64 and unsupported layouts. No proof of sound quality, rights, or full WAV compatibility.

03B: design and qualify owner-bound original-media library separate from immutable ScoreVersion exports; explicit private import, authenticated download, safe attachment name and fixed media type; no fabricated score, no silent lossy conversion, no public exposure. Native PostgreSQL concurrent quota and rollback tests; serialize quota writes under existing user/project lock order. Reuse shared storage quota accounting for both old and new artifacts; bounded quarantine stream, validate exact bytes, persist atomically and recheck hash, no path from user input, fail closed. No upload endpoint until request/body/temp limits, authorization/CSRF, deletion and cleanup verified. New schema only after separately authorized migration.

03C: strict bounded SMF MIDI and MusicXML admission (no DTD/entity, external fetch or ZIP by default). Preserve original bytes and provenance; score conversion only for independently verified lossless supported subset. Unknown rights remain private/unverified. No user media in public repo.

03D: 180 s browser/worker rendering with chunked processing, explicit memory/work/time budgets, cancellation, and Genos PCM16 44.1 kHz stereo preset. Existing 60 s renderer remains unchanged until qualification. 300/600 s require separate capacity/storage decisions; do not silently raise quotas. Extend composer and Metal Rock style separately; current C01 style list is classical/pop/ambient/jazz. Native WAV storage distinct from transient preview.

03E: full synthetic authenticated tests, Firefox/Android, owner isolation, deletion, byte/hash integrity, PostgreSQL 18.7 concurrency, resource profiling and physical listening/device compatibility. Explicit owner-authorized staging only after SHA-bound CI and approval; no claim of Yamaha physical playback without evidence.

LIVE_RELEASE_HOLD = PRESERVED. No merge, live migration, deploy, paid provider call or flag change in 03A. Tests and private file inspection are separate from product admission.
