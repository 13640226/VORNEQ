# MUSIC-C01 ? Independent Symbolic Music Composer

Base 6717806c389fd451e14ba1766f77c02b58deb03f. Plan SHA256 4da34783985ece95b69b45049e06112434197301cd18dcf09e67118554fc7380. LIVE_RELEASE_HOLD = PRESERVED.

C01 is a separate standard-library Python engine, not a provider, model registry entry, Django route, financial admission service, or mock receipt. Typed ComposeSpec produces an immutable Score with tracks, notes, diatonic chords, sections, key and tempo map. Export returns real SMF Type 1 bytes only after a bounded independent reader compares the parsed events with the score. The writer emits explicit statuses and a conductor track; no SysEx, controllers, pitch-bend, running status, external assets or arbitrary metadata. One track per channel; zero-based percussion channel 9; note-off before same-tick retrigger; all notes paired; final tick preserved. Limits: 20..400 BPM, 1..256 bars, 3/4 or 4/4, 30 conventional Western key spellings, <=16 musical tracks, 100000 notes, 4 MiB output. Five generated tracks: melody, harmony, bass, arpeggio, percussion. Four rule-based style profiles (classical-inspired, pop, ambient, jazz-inspired), natural major/minor, triads or seventh chords, motifs, voice leading, section variation and tonic ending. Versioned integer PRNG; no external corpus or artist imitation. Not a guarantee of professional artistic quality. Nonzero cents represented in the model but export rejected pending safe channel allocation. No claims of authentic Persian music or audio generation. No paid calls, real assets, DB/ledger/storage, hosted execution, gate changes, new packages, UI or deployment. Existing compose evaluator remains synthetic and unchanged. General MIDI program numbers are used; actual instrument playback depends on the target device. Independent reader verifies only our restricted output subset, not arbitrary MIDI import. Hardware compatibility and audio quality require separate tests.

Example (local Python):
```python
from apps.ai_core.music_composer import ComposeSpec, compose, export_midi, validate_midi
score = compose(ComposeSpec("A minor", "classical", 100, 32, 42, 4))
data = export_midi(score)
report = validate_midi(data, score)
```

Golden digests and semantic tests verify cross-version reproducibility; resource and actual file samples are separate qualification evidence. No live release approved.
