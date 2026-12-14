# MUSIC-PLAYBACK-02A-R1 — local qualification

Baseline main: 595e02c7d791572d0a39a4db96cc76ad65027297.
Existing owner-bound MIDI endpoint is reused. No server audio rendering, network
provider, paid calls, score mutation or new persistent artifact.
Mixer uses one gain and stereo panner bus per used MIDI channel. Preview waves
are procedural, not General MIDI timbre fidelity. Mixer state persists across
pause/resume and resets on stop, natural end or page lifecycle reset.
WAV uses an explicit same-origin dedicated Worker and a snapshot of channel
gain, pan, mute and solo. Monitor volume is not exported. PCM24 stereo 48 kHz.
The loaded score is required (play, preferably pause before export).
Limits: 60 s, 4096 notes, 64 concurrent notes, 16 channels, 24 million
note-sample iterations, 2,880,000 frames. WAV max 17,280,044 bytes,
Float32 mix arrays max 23,040,000 bytes excluding runtime overhead/copies.
Worker deadline 30 s; stop/reset cancels pending render; blob URL is revoked.
Export may be cancelled at natural completion. No offline/real-time waveform
parity claim; live compressor, oscillator envelopes and drum synthesis differ.
The feature shares the current playback flag in this local candidate; no flag
changes or rollout authorized. Localization strings and all-theme contrast
must be qualified before release.

Local Node 24.19.0: exact worker and parser 16/16 PASS (10 worker, 6 parser).
Initial spectral fixture failed due to off-bin rectangular-window leakage;
corrected aligned bins 432/448 Hz, 440 Hz reference and 880 Hz harmonic.
Authenticated Edge 159 on local Django, two synthetic users, temp SQLite only:
17/17 PASS. Session established by test client force_login. Owner MIDI 200,
other owner 404, anonymous 302, exact 1463 byte MIDI verified.
Real downloaded WAV 6,144,050 bytes, 48 kHz PCM24 stereo, hard-left solo
right-channel PCM sum-of-squares 0. SHA-256:
663133c634f88d890111b44f857aeb49959f8918a15e9d66fee929aecd318c91.
Artifact count and Score digest unchanged. Download in isolated browser profile.
Full PostgreSQL regression NOT RUN (Docker unavailable; RAM gate fluctuated).
Firefox/Android, full accessibility, physical listening, peak memory profiling,
worker cancellation stress and hosted qualification remain open.
LIVE_RELEASE_HOLD = PRESERVED.

## R2 candidate evidence

Chrome on the same laptop and local synthetic authenticated Django pathway:
17/17 PASS, exact same 6,144,050-byte WAV SHA-256 as Edge. No score or
artifact changes. Firefox/Android remain untested. The exact product JS
and template are unchanged from R1. The local browser harness and driver
were recorded separately by hash; raw temporary database and WAV excluded.
Existing GitHub CI is unchanged; Node tests are separately executed locally.
The PR is draft, no merge or deployment authorization.

## R3 localization and keyboard qualification

The 10 previously missing Mixer/WAV strings are now translated in each of
German and Persian. Both catalogs passed msgfmt --check --check-format
(existing missing PO header metadata warnings remain). Scoped English,
German and Persian actual Django pages were checked in Edge using synthetic
test sessions and temp SQLite only. 24/24 browser controls passed, including
20 distinct control labels, ArrowLeft gain adjustment, Tab to pan/mute,
Space toggle, WAV export and invariant artifact count/score digest.
Normal enabled Play contrast ratios: navy 6.27, light 4.62, vorneQ 4.62,
blue 6.89, gold 8.96, emerald 8.28, purple 6.06. Persian dir=rtl.
Exact WAV SHA-256 remained 663133c634f88d890111b44f857aeb49959f8918a15e9d66fee929aecd318c91.
The initial generated harness had a syntax-escaping error; corrected rerun
passed. One loopback connection reset occurred on browser shutdown after
the controls passed; process exit 0. No full WCAG/assistive technology,
Firefox/Android, hosted or physical acoustic qualification claimed.
Raw R3 harness is local. CI on the revised candidate is required separately.
