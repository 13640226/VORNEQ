# SEEK-01B-A-R3-R12-FIX02 — bounded transient range admission LAB

Parent 73abed77aa185a4962e5c32c21b982909ca1627b.
FIX01 CI 49501185361 complete, 11 success, 1 skip. PG18.7/3.12
4116 tests, 25 skips, 815.370s; 2 supplementary tests PASS.
FIX01 Browser LAB 49501185506: Firefox 144.0.2 both modes acquired metadata
(duration 180s) and first 206 (0-2097151/31752044), then 429 and media error 2
at seek 145s. Server logs show nearby overlapping 206/429 responses.
This is evidence of admission rejection, not proof of which budget exhausted.
Chromium both modes still failed before navigation: No usable sandbox.

FIX02 logs snapshot-vs-verified-read rejection separately and adds bounded
range-playback admission retry (max 31 attempts, 1.5s retry deadline, 50ms
interval; a successful admitted rebuild may take longer). No cap increased,
no retry of integrity errors, no wait with reservation held or inside outer
transaction, no download retry. Explicit Boolean LAB-only default-off gate;
browser harness enables it for both host modes. Persistent saturation retains
429. Tests include simulated transient/persistent admission in native Django
responses and default-off, production and transaction gates. This is not a
guarantee of resource fairness, browser recovery under sustained saturation
or proof of precise original rejection stage. All new evidence pending.

No CSP/sandbox changes. Chromium requires a separately approved compatible
sandbox environment; do not disable protections. Same four-job matrix.
No main CI change, merge, deploy, live migration, PR #866 change.
LIVE_RELEASE_HOLD = PRESERVED.
