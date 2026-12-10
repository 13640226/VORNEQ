# FIX05D — Streaming Export & Download LAB

Owner-authorized experimental scope only. No merge, deploy, live migration, main changes, real data or paid service. LIVE_RELEASE_HOLD = PRESERVED.

Parent: FIX05C-R2-RETRY05, commit d001ecdf373d84435d15bf38d2c11611cea2fd62.
Historical evidence ZIP SHA-256 8352f603cad45660b698d989281a42343290ac8c7e8e42a919e5f83b4af85d72.
Manifest 91/91 independently recomputed; SHA-256 f31f6d0ed4ca74a9a4660e16803ed004a1b8d6b6ac71ddd3bfb11da31f0f50c4.
Read LAB qualification only; FIX05B defects, full performance and concurrency HOLD remain.

The overlay reconstructs the exact verified FIX05C tree and changes three existing files plus one new staging module. No database schema change. Parent historical tree and evidence remain unchanged.

V2JSON: private OS temporary file, bounded canonical writer, full readback before publication, database transaction and existing owner/project locking and quotas, full verified chunked database readback, file response only after job completion. The durable BinaryField INSERT still requires one bounded complete bytes value. Download response uses 64 KiB chunks after entire file verification; no DB work in the response iterator. Existing bytes-returning services remain admitted and compatible. MIDI and MusicXML keep their existing behavior.

Private staging handles are bounded to two per process, including response lifetime. This is not global worker/host admission qualification. Scratch data need not be durable: database fsync and synchronous_commit remain on. No public staging path; failed output is discarded. Network interruption can truncate a response, detectable by Content-Length and digest, not a durable partial artifact. WSGI-style synchronous streaming tested; ASGI/server/proxy behavior not qualified.

Original Studio assertions retained; one V2JSON response assertion now consumes the stream rather than .content. Re-run core, studio, integration and differential on SQLite and PG18.7 for both trees; 17 targeted tests on FIX05D per backend. 100k historical fixture, three fresh-process paired HTTP POST and GET samples per tree, exact canonical bytes/digest, RSS and cgroup peak. No P95/P99, global concurrency or production release qualification.
