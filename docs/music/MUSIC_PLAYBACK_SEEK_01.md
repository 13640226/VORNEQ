# MUSIC-PLAYBACK-SEEK-01 — bounded native single-range playback

Observed in Staging 2026-12-14: owner reports a stored 180-second WAV plays but timeline seek fails; screenshot shows playback at 0:28 and stale error. Existing play endpoint explicitly has no range contract. No claim that all error causes are independently established.

LAB scope: private authenticated single byte ranges (200/206/416), bounded parser, exact Content-Range and Content-Length, strong private ETag/If-Range fallback, no-store, verified temporary snapshot before every response, bounded iterator with response closure, no public cache. Download remains full-file; no multipart ranges. Frontend clears stale playback errors and ignores interrupted prior play promises. Existing stored assets unchanged. No schema or flag changes.

Cost: each range request still verifies the full asset through the existing owner-bound service; repeated seek resource/latency and concurrency on Render 512 MB are not qualified by unit tests. Real long WAV browser seek, cancellation/cleanup, cross-browser and staging resource qualification remain gates. No live change, merge, or deployment authorized here. LIVE_RELEASE_HOLD = PRESERVED.
