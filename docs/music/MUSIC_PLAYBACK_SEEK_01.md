# MUSIC-PLAYBACK-SEEK-01 — bounded native single-range playback

Observed in Staging 2026-12-14: owner reports a stored 180-second WAV plays but timeline seek fails; screenshot shows playback at 0:28 and stale error. Existing play endpoint explicitly has no range contract. No claim that all error causes are independently established.

LAB scope: private authenticated single byte ranges (200/206/416), bounded parser, exact Content-Range and Content-Length, strong private ETag/If-Range fallback, no-store, verified temporary snapshot before every response, bounded iterator with response closure, no public cache. Download remains full-file; no multipart ranges. Frontend clears stale playback errors and ignores interrupted prior play promises. Existing stored assets unchanged. No schema or flag changes.

Cost: each range request still verifies the full asset through the existing owner-bound service; repeated seek resource/latency and concurrency on Render 512 MB are not qualified by unit tests. Real long WAV browser seek, cancellation/cleanup, cross-browser and staging resource qualification remain gates. No live change, merge, or deployment authorized here. LIVE_RELEASE_HOLD = PRESERVED.

## SEEK-01B-A — Ressourcenkontrollen vor Merge/Deployment (Kandidat)

Grundlage: unabhängige Architekturprüfung (Claude, 2026-12-15) auf Kandidat `990cf6b15f589f331a973866095a6565e3a43f7c`, Befunde CL-MUS-01 bis CL-MUS-04.

1. **Range-Prüfung vor jeder Rekonstruktion (CL-MUS-03).** Eigentümerprüfung über Metadaten (`owned_audio`, fremder Eigentümer weiterhin 404), danach Syntax- und Größenprüfung des Range-Headers. Ungültige Bereiche erhalten 416, ohne dass ein Chunk gelesen wird. Gültige Bereiche durchlaufen unverändert die vollständige Verifikation; Größe und SHA-256 müssen mit der Vorprüfung übereinstimmen.
2. **Obergrenze je 206-Antwort (CL-MUS-02).** `VORNEQ_MUSIC_AUDIO_MAX_RANGE_BYTES`, Standard 2 MiB, gültig 64 KiB bis 64 MiB, ungültige Werte schlagen geschlossen fehl. Offene Bereiche (`bytes=N-`) werden gekürzt; der Browser fordert den nächsten Bereich selbst an. Hält keinen synchronen Worker für den gesamten Rest der Datei.
3. **Eigener Slot-Pool für Audio-Lesezugriffe (CL-MUS-01).** `read_slot` mit eigenen Advisory-Lock-Schlüsseln (`read-user`, `read-global`), `VORNEQ_MUSIC_AUDIO_MAX_CONCURRENT_READS` (2) und `VORNEQ_MUSIC_AUDIO_MAX_GLOBAL_READS` (4), gleiche Zeitbegrenzung. Wiedergabe und Download verbrauchen keine Kompositions-/Render-Slots mehr.
4. **Medientaugliches 429 (CL-MUS-04).** Bei vollem Lese-Pool liefern Wiedergabe und Download eine leere 429-Antwort mit `Retry-After: 2` und `no-store` statt einer HTML-Seite.

Unverändert: Mehrfachbereiche bleiben 416 (bestehender Test), vollständige SHA-256-Verifikation je gültigem Bereich (O(n) bleibt bis STREAMING-01A), Download ohne Range.

Neue Tests: 4 (in `test_audio_library_03b.py`); sie schlagen gegen `990cf6b` fehl und bestehen mit dieser Änderung. Lokal (SQLite, Python 3.13): `apps.music_studio` 128 Tests, 1 Fehlschlag identisch auch ohne diese Änderung (Übersetzungsumgebung, `test_persian_is_rtl_and_german_ltr`). Natives PostgreSQL, vollständige Regression, Browser-LAB und Render-Ressourcen: NICHT VERIFIZIERT. Kein Merge, kein Deployment, keine Migration. LIVE_RELEASE_HOLD = PRESERVED.

### SEEK-01B-A-R2 — Testkorrektur nach CI auf PR #866

CI `test-postgres-18 (3.11)` auf Merge `f313101` (Kopf `c0c7b2c`): 4071 Tests, 2 Fehlschläge, beide in `test_seek_01b_a_reads_do_not_consume_job_slots` (206/200 statt 429). Ursache: PostgreSQL-Advisory-Locks sind innerhalb derselben Sitzung reentrant; der Test belegte die Slots in derselben Verbindung. Produktionscode unverändert. Korrektur: dieser Test nur auf SQLite; neu `test_seek_01b_a_read_and_job_key_pools_are_disjoint`, `test_seek_01b_a_busy_read_is_empty_429` (beide Backends) und `AudioReadSlotConcurrencyTests` (nur PostgreSQL, Slots in getrennten Sitzungen gehalten). Mutationstest: mit `job_slot` statt `read_slot` in `verified_audio` schlagen die PostgreSQL-Tests fehl (3 Fehlschläge). Lokal PostgreSQL 16.15: `test_audio_library_03b` 34 Tests OK. CI auf PostgreSQL 18.7: NICHT VERIFIZIERT bis zum nächsten Lauf.
