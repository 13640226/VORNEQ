# MUSIC-PLAYBACK-01 — candidate, default off

Owner-bound, verified MIDI generated on explicit GET from the immutable canonical score, no artifact creation and no third-party service. Requires both Studio flags plus VORNEQ_MUSIC_PLAYBACK_ENABLED=true. No live flag changes authorized by this branch. Existing export and Note Inspector contracts are unchanged.

The browser reader admits only the project's generated SMF type 1, PPQ 480, explicit note/program and tempo events; no arbitrary MIDI, running status, SysEx or device I/O. Limits: 256 KiB, 4096 events/notes, 300 seconds, 64 simultaneous notes (client validation), 128 live scheduled oscillator nodes. Browser audio starts only on click; pause, stop, volume, progress, hidden-page stop, pagehide stop. Sound is a deliberately approximate oscillator preview, not General MIDI soundfont or a Yamaha device emulator. Nonrepresentable scores fail closed; no silent conversion of microtonal/automation data. Real-browser acoustic output, accessibility, timing jitter, interruption and load qualification remain pending; no claim of production readiness. No migration, financial call or paid service.

LIVE_RELEASE_HOLD = PRESERVED.

## R1 scheduling contract (candidate, not merged)

Use the AudioContext clock as the scheduling authority. Schedule against absolute note
times with a 2 s lookahead, 100 ms start lead and 512 scheduled-node budget; retain the
64 simultaneous-score-note cap. When the scheduled-node budget fills, defer only future notes and fail closed at a
missed audio deadline rather than silently dropping notes. Paused notes resume from the fixed resume position; ended
notes are skipped only at resume. Interruption closes the audio context.
Bound response storage to the declared byte length (14–262144 bytes), reject mismatch,
cancel failed streams and abort after 15 s. No live feature flag or server change.
A 2 s lookahead is not a guarantee under arbitrary main-thread stalls or browser suspension.

## R2 dense scheduling

A bounded queue defers future events instead of rejecting dense valid scores at 512
scheduled nodes. The absolute deadline and incomplete-schedule checks remain fail
closed. Parser tests exercise 4096 notes, 64 simultaneous voices, and rejection above
those limits. A synthetic dense fixture has 4096 notes over 8 seconds, in four channels.
Browser lab measurements are graph-level, not physical acoustic certification.

Run the explicit Chromium browser labs with Node.js 24 and VORNEQ_LAB_BROWSER set to the executable:

- node apps/music_studio/tests/playback_browser_clock.lab.cjs
- node apps/music_studio/tests/playback_browser_dense.lab.cjs

Both use synthetic MIDI, loopback HTTP and a temporary browser profile. Firefox, Android, physical audio and authenticated Django workflow are outside these tests.
