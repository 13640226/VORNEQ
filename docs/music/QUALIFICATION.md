# Music Studio Qualification (INV-09)

Audit reference: 2026-12-13T18:49:25Z (audit session began; observations taken during this session)

Snapshot scope: a30d06e80146a960ba7ce28d8ea1eeca0d0a2df9. Source and control-plane observations only; no live shell, DB query, paid call, config change, deploy or migration. Values not observed are UNKNOWN. This dated snapshot is not a permanent assertion about live state.

| Feature | Source at pinned main | Evidence scope |
|---|---|---|
| Persistent projects / versions | apps/music_studio/models.py, services.py, migrations/0001 and 0002 | source + synthetic tests |
| Immutable versions and chain/digest | services.py _checked_version, save_score_version; core score.py | source + synthetic tests |
| MIDI / MusicXML / V2JSON export | services.py, views.py; composer midi.py, musicxml.py | native fixture tests; narrow formats refuse unrepresentable V2 data |
| Rational timing | apps/ai_core/music_core/time.py | exact MusicTime contract; synthetic tests |
| Microtonal sounding pitch | apps/ai_core/music_core/pitch.py | rational centicents; not all export formats lossless |
| Owner isolation and HTTP gates | apps/music_studio/views.py, services.py, vorneq_app.py | both service and workspace flags; owner-bound, CSRF, read-only download |
| Resource admission | services.py _preflight_version, jobs.py | SQL byte probe, payload ×17 <= per-job budget (default 320 MiB), default 2 per-user/4 global slots, 120s job timeout |
| Note Inspector 02B-A | PR #858 only (not main at snapshot) | bounded read-only candidate; six declared new methods |

Historical source: docs/music/MUSIC_STUDIO_02A.md, including FIX05 evidence references and two-gate reconciliation; do not promote historical benchmark to new candidate proof. Existing project listing defers score payload; version_detail currently loads and verifies full V2 score under existing job admission. Large-score decoding cost remains. SQLite slots development-only. Real repertoire combining microtones, complex/irregular meters, tempo changes and nonstandard tuplets not independently validated; rational policy supports admitted denominators, not arbitrary irrational durations. No evidence that every export preserves these features; explicit refusal is required where lossless conversion impossible.

## Test inventory
Static count of test_ method declarations (not independently enumerated discovered/executed test IDs):
- test_music_studio_01.py: 17
- test_music_studio_02a.py: 20
- test_music_studio_02a_fixes.py: 15
- test_music_studio_02a_fix05.py: 22
Total 74 declarations in these four files. Feature-by-feature executed count UNKNOWN; cannot sum subtests as distinct tests. #820 PG18.7 aggregate 3999 tests/24 skips does not establish music-specific execution identities. See OPERATIONS_STATE.md.

## Note Inspector candidate
[#858](https://github.com/13640226/VORNEQ/pull/858), head 2e4f290e889564cf68ad585100fbd9b70a73e555; 64 notes maximum, opt-in GET notes=1, track/event order, exact rational start/duration and sounding pitch; no mutation. Six methods verified by source read, not seven: exact microtonal/time/cap, empty, default/duplicate query denial, three-locale no mutation, other-user/disabled gate, preflight resource denial. Current exact-head CI pending. No pagination or bounded full-score load. Recommend explicit total/displayed count and projection_mode, accessible FA/DE/EN table and 100k fixture qualification in follow-up. Full score remains canonical; no parallel persisted JS score. Time windows use exact MusicTime; pitch separately rational; a window API alone does not achieve partial DB payload loading. Derived index if needed must be reproducible and integrity-bound to canonical version. Keep track/overlap semantics, caps, stable cursor, stale-version denial and owner checks.

## Qualification status
SOURCE_IMPLEMENTED / SYNTHETIC_LAB_EVIDENCE; STAGING_VERIFIED and PRODUCTION_VERIFIED not established here. Browser Firefox/Chromium/WebKit, NVDA, RTL, responsive layout, real repertoire and exact-head performance unknown. Runtime gates UNKNOWN. Next: 02B-B window projection, 02B-C read-only piano roll, 02B-D intent-based immutable editing with expected version conflict, 02B-E qualification, Web Audio, large-score virtualization, MIDI hardware bridge, DSP/AI mixing and mastering. No hardware/network activation in this stage.
