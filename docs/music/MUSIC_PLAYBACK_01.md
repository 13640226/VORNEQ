# MUSIC-PLAYBACK-01 — candidate, default off

Owner-bound, verified MIDI generated on explicit GET from the immutable canonical score, no artifact creation and no third-party service. Requires both Studio flags plus VORNEQ_MUSIC_PLAYBACK_ENABLED=true. No live flag changes authorized by this branch. Existing export and Note Inspector contracts are unchanged.

The browser reader admits only the project's generated SMF type 1, PPQ 480, explicit note/program and tempo events; no arbitrary MIDI, running status, SysEx or device I/O. Limits: 256 KiB, 4096 events/notes, 300 seconds, 64 simultaneous notes (client validation), 128 live scheduled oscillator nodes. Browser audio starts only on click; pause, stop, volume, progress, hidden-page stop, pagehide stop. Sound is a deliberately approximate oscillator preview, not General MIDI soundfont or a Yamaha device emulator. Nonrepresentable scores fail closed; no silent conversion of microtonal/automation data. Real-browser acoustic output, accessibility, timing jitter, interruption and load qualification remain pending; no claim of production readiness. No migration, financial call or paid service.

LIVE_RELEASE_HOLD = PRESERVED.
