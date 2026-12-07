# MUSIC-STUDIO-01 — Product foundation on Music Core V2

Status: implementation behind VORNEQ_MUSIC_STUDIO_ENABLED (default false). No URL,
public upload, payment, hardware access, playback or publishing is exposed.
This is a product foundation, not a live release authorization.

## Canonical architecture

Music Core V2 is the persisted domain, not the narrower C01 composer. The original
Music Core and its compatibility contracts are unchanged.

- MusicProject: private owner-bound project.
- MusicScoreVersion: canonical V2 Score bytes (UTF-8 text), SHA-256, native
  ScoreVersion ID, parent ID, sequence number, generator metadata and stable
  export title. A project row lock serializes version insertion; duplicate
  score content is idempotent per project. Reusing an old score returns the old
  version, not a new branch or history entry.
- Read: validate exact score bytes, owner, V2 native version digest and immediate
  parent linkage. V2 serialization validates the closed typed object graph.
- Ordinary SQL UPDATE of saved versions and artifacts is refused on SQLite and
  PostgreSQL. DELETE remains available for project/account erasure. This does
  not protect against privileged DDL or arbitrary hostile database inserts.
- MusicArtifact: immutable private export bytes, content digest, size, kind,
  filename and descriptive provenance/rights metadata. Integrity is checked
  before returning an existing artifact. Rights are UNKNOWN/PENDING, not
  verified copyright ownership or permission to publish.
- save_score_version accepts trusted, already validated typed V2 scores only,
  checks owner provenance, and refuses foreign-owner track provenance.
  It is not an external input admission API.
- C01 is a deterministic composition adapter. from_c01 and to_c01 are the
  existing strict, lossless bridge for the C01-representable subset.

## Export and compatibility

| Format | Contract |
|---|---|
| v2json | Native canonical V2 ScoreVersion, including parent and full score. No conversion to C01. |
| MIDI | Existing C01 writer, after exact V2-to-C01 projection. Existing golden MIDI digests unchanged. |
| MusicXML 4.0 | C01 projection, notes, ties, voices, percussion, tempo, key mode, meter, sections and instrument metadata checked. Own voice/byte budgets. |

MIDI and MusicXML are restricted performance/notation exports, not a lossless
representation of arbitrary V2 scores. V2-only content which cannot be represented
by C01 is explicitly rejected (EXPORT_UNREPRESENTABLE_V2); the native export is
available instead. No rounding microtones, dropping automation or other silent
conversion. Some C01 scores may still exceed format-specific limits. MusicXML
validation is for the generated UTF-8 subset only; no external XML intake or
claim of full MusicXML schema validation. Independent music21 cross-check is
optional and may be skipped if not installed. No new runtime dependency.

## Recovered historical capability inventory

Source: PRs #815 (C01), #816 (C02A), #817 (C02B), #818 (Music Core V2 HOT_FULL),
docs/architecture/MUSIC-CORE-V2-contract.md, and the original local FIX-08E/F
evidence. The V2 core defines exact rational time and pitch, tempo/meter/key maps,
microtones, notation, tuning tables, events (note, CC, pitch bend, channel/poly
pressure, program, marker), source-of-truth tracks, arrangement, harmony,
automation, deterministic step patterns, generic style/genre/voice/instrument/
sound/device registries, rights and provenance. About 190 genre identities
include Persian, regional, electronic and fusion styles; these are definitions,
not a trained or qualified composer for every style.

Historical LAB bounds: 100,000 notes, 400,000 events, 64 tracks, 65,536 harmony
entries, 1,024 sections, 256 automation lanes, 200,000 automation points,
100,000 registry records and 64 MiB canonical serialization. These are not
hosted latency, concurrency or memory guarantees. Product limits and format
limits must be measured independently.

music_catalog exposes the existing descriptive registry to authenticated
private service callers only, with the feature flag enabled:

- Yamaha Genos first generation (documented profile; USB MIDI, DIN, 32 channels,
  CC/Clock/Note/Program/Pitch Bend, scale tuning, line/digital out, internal WAV
  recorder; USB MIDI is not USB audio).
- KORG Pa5X, Roland E-A7, Ketron EVENT, Casio CT-X: placeholders, not hardware
  qualified profiles. Generic MIDI 1.0 is a placeholder too.
- All existing device qualifications remain UNVERIFIED. Capability is not
  permission. may_send denies all operations in the pure core.

Preserved target architecture: local-first MIDI discovery/input/output, playback,
recording, timing, voice and style mapping, hardware-specific adapters,
microtonal tuning, Persian modal data, DAW UI, music and audio export,
licensed sound assets, Game Studio audio reuse. No physical device connection,
SysEx, firmware change, audio capture, external import or hosted playback is
implemented here. Add these separately based on vendor documentation, verified
rights and actual hardware testing. Do not equate style taxonomy with generation
or MIDI file export with live MIDI hardware transport.

## Historical and current verification boundaries

PRs #815–818 were merged; four PR CI matrices contained 44 successful jobs
and the post-merge CI and Security Audit workflows succeeded. PR #818 local
qualification reported 7,212 executions (6,973 passed, 239 skipped, zero
failures/errors), with 139 pure tests, 54 contract classes, 1,876 type injection
trials and 3,456 concurrency controls.

On 2026-12-07 the original FIX-08E and FIX-08F FINAL_SHA256SUMS manifests were
rehashed and all 3,468 and 1,649 listed files verified. The FIX-08F manifest
SHA-256 is 611eb9ea39c6eac86fe25026ccf77f63b5064d2deac723d918bee5ee5d66a883;
FIX-08E manifest SHA-256 is
8bd95672982d53b32b02084e68e89d181fa15b3bc3d021da9b1ffa98ef1aeef5.
Original evidence remains outside the repository.

Historical Python 3.14.3 synthetic 100k fixture (16 tracks): build/validate P95
1.348983 s, build/hash P95 1.724912 s, dumps P95 0.391202 s, loads/validate
P95 2.256887 s (20 repeats). Cold P95 1.895383 s and warm P95 1.859172 s
(100 observations each); peak reference RSS 186748928 bytes. The historical
fixture's canonical SHA-256 is
4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d.
These numbers are not semantic musical analysis or a new hosted SLA.
The product regression test reconstructs that fixture, checks the exact digest
and persists and reads a private 100k-note V2 score. No hardware-dependent
two-second assertion is imposed on portable CI.

New migrations 0001 and 0002 are not authorized for live application. The
initial migration is revised before first merge; no live tables are claimed.
LIVE_RELEASE_HOLD = PRESERVED.
