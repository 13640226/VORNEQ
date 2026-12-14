# MUSIC-STUDIO-02B-A — bounded native note inspector

2026-12-13. First product-facing slice toward a piano roll; not an editor,
audio player, or hardware connection. Parent main 680e69e0a06bb09269e351b52cdda8bd490b340e.

The existing authenticated, owner-bound immutable version detail route
offers an opt-in GET ?notes=1 projection. At most 64 NoteEvent rows in
canonical track/event order; timing uses exact rational quarters, sounding
pitch exact rational semitones above MIDI 0 (including microtones), and
velocity 1–127. Other events are not represented in this preview; full
canonical V2 score and exports are unchanged. No new endpoint, data
mutation, migration, settings or flags. Existing memory admission and
integrity checks remain before projection. Extra projection output is
bounded; existing full-score decoding cost remains. EN/DE/FA strings
added, HTML table and logical existing styles; browser/AT and translation
compilation not independently qualified until CI and manual checks.

Six additive test methods: exact values and cap, empty projection,
default/duplicate opt-in denial, native three-locale owner HTTP read
without mutation, other-user/disabled denial and resource preflight.
Fresh CI required. No test removal or workflow changes.

Next: paginated time-window read contract, keyboard-accessible piano roll,
immutable editing commands, then local audio playback and separate hardware
qualification. No paid provider calls or external network at runtime.

MERGE_AUTHORIZATION=NONE
OPERATIONAL_QUALIFICATION=HOLD
LIVE_RELEASE_HOLD=PRESERVED
