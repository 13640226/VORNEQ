"""Editable rhythm patterns and accompaniment on the existing score model.

A rhythm holds one pattern per section kind (intro, main, fill, break,
ending). ``arrange`` turns it and a chord per bar into an ordinary Score, so
the existing verified MIDI and MusicXML writers apply unchanged.

This writes no arranger style file. Yamaha SFF and KORG styles are vendor
formats without a public specification here. Drum notes are limited to the
General MIDI percussion range and no bank select or SysEx is sent.
"""
from dataclasses import dataclass, replace
from types import MappingProxyType

from .errors import ComposerError
from .harmony import voicing
from .models import (PPQ, STYLES, Chord, Key, Note, Score, Section, TempoEvent, TimeSignature, Track,
                     integer, name_ok, note_key, validate_score)
from .scales import key_info, nearest_pitch

MAINS = ("Main A", "Main B", "Main C", "Main D")
FILLS = ("Fill A", "Fill B", "Fill C", "Fill D")
KINDS = ("Intro",) + MAINS + FILLS + ("Break", "Ending")
MAX_PATTERN_BARS = 8
MAX_DRUM_LANES = 16
GM_DRUMS = range(35, 82)
HITS = MappingProxyType({"o": 50, "x": 80, "X": 110})
BASS = MappingProxyType({"R": 0, "3": 1, "5": 2, "8": 0})
REST, HOLD = ".", "-"
RELEASE = 20  # ticks of silence before the next step
SIGNATURES = MappingProxyType({3: TimeSignature(3, 4), 4: TimeSignature(4, 4), 6: TimeSignature(6, 8)})


@dataclass(frozen=True)
class Pattern:
    """Step grids as text, one character per step.

    Drums: ``o x X`` (soft, normal, accent). Chords: the same, ``-`` holds.
    Bass: ``R 3 5 8`` (root, third, fifth, octave), ``-`` holds.
    """
    kind: str
    bars: int = 1
    meter: int = 4  # 3 and 4 count quarters (3/4, 4/4), 6 counts eighths (6/8)
    steps: int = 4  # per counted note; 6/8 allows 1 (eighths) and 2 (sixteenths)
    drums: tuple = ()  # ((GM note, grid), ...), ascending
    bass: str = ""
    chords: str = ""

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ComposerError("unknown section kind")
        integer(self.bars, 1, MAX_PATTERN_BARS, "pattern bars")
        if type(self.meter) is not int or self.meter not in SIGNATURES:
            raise ComposerError("invalid meter")
        if type(self.steps) is not int or self.steps not in ((1, 2) if self.meter == 6 else (2, 3, 4)):
            raise ComposerError("invalid step resolution")
        if type(self.drums) is not tuple or len(self.drums) > MAX_DRUM_LANES:
            raise ComposerError("invalid drum lanes")
        last = -1
        for lane in self.drums:
            if type(lane) is not tuple or len(lane) != 2 or type(lane[0]) is not int or lane[0] not in GM_DRUMS:
                raise ComposerError("invalid drum lane")
            if lane[0] <= last:
                raise ComposerError("drum lanes must ascend")
            last = lane[0]
            self._grid(lane[1], HITS, False)
        for grid, allowed in ((self.bass, BASS), (self.chords, HITS)):
            if grid != "":
                self._grid(grid, allowed, True)

    @property
    def length(self):
        return self.bars * self.meter * self.steps

    def _grid(self, grid, allowed, holds):
        if type(grid) is not str or len(grid) != self.length:
            raise ComposerError("grid length does not match the pattern")
        bar = self.meter * self.steps
        for i, c in enumerate(grid):
            if c == HOLD and holds:
                # The chord may change at the bar line, so nothing sounds across it.
                if i % bar == 0 or grid[i - 1] == REST:
                    raise ComposerError("hold without a note in this bar")
            elif c != REST and c not in allowed:
                raise ComposerError("invalid step")

    def with_step(self, lane, index, value):
        """Copy with one step changed; lane is "bass", "chords" or a drum note."""
        integer(index, 0, self.length - 1, "step index")
        if type(value) is not str or len(value) != 1:
            raise ComposerError("invalid step")

        def put(grid):
            grid = grid or REST * self.length
            return grid[:index] + value + grid[index + 1:]
        if lane in ("bass", "chords"):
            return replace(self, **{lane: put(getattr(self, lane))})
        if type(lane) is not int:
            raise ComposerError("unknown lane")
        lanes = dict(self.drums)
        lanes[lane] = put(lanes.get(lane, ""))
        return replace(self, drums=tuple(sorted(lanes.items())))


@dataclass(frozen=True)
class Rhythm:
    name: str
    style: str
    patterns: tuple
    bass_program: int = 33
    chord_program: int = 0

    def __post_init__(self):
        if not name_ok(self.name) or type(self.style) is not str or self.style not in STYLES:
            raise ComposerError("invalid rhythm name or style")
        integer(self.bass_program, 0, 127, "program")
        integer(self.chord_program, 0, 127, "program")
        if type(self.patterns) is not tuple or not self.patterns or any(type(p) is not Pattern for p in self.patterns):
            raise ComposerError("invalid patterns")
        if len({p.kind for p in self.patterns}) != len(self.patterns):
            raise ComposerError("duplicate section kind")
        if len({p.meter for p in self.patterns}) != 1:
            raise ComposerError("one meter per rhythm required")

    def pattern(self, kind):
        for p in self.patterns:
            if p.kind == kind:
                return p
        raise ComposerError("rhythm has no such section")

    def with_pattern(self, pattern):
        if type(pattern) is not Pattern:
            raise ComposerError("typed pattern required")
        others = tuple(p for p in self.patterns if p.kind != pattern.kind)
        return replace(self, patterns=tuple(sorted(others + (pattern,), key=lambda p: KINDS.index(p.kind))))


@dataclass(frozen=True)
class Part:
    """One section with one chord degree (0-6) per bar; the pattern repeats."""
    kind: str
    degrees: tuple
    tempo_bpm: int | None = None


def _spans(grid, allowed):
    """(start, length, character) of every sounding note."""
    i = 0
    while i < len(grid):
        if grid[i] in allowed:
            end = i + 1
            while end < len(grid) and grid[end] == HOLD:
                end += 1
            yield i, end - i, grid[i]
            i = end
        else:
            i += 1


def _bass(chord, symbol):
    root = nearest_pitch(chord.pitch_classes[0], 41, 36, 47)
    if symbol == "8":
        return root + 12
    pitch = root
    while pitch % 12 != chord.pitch_classes[BASS[symbol]]:
        pitch += 1
    return pitch


def _quarters(signature, beats):
    """The score counts quarters per minute; 6/8 is felt in dotted quarters."""
    integer(beats, 14, 400, "tempo")
    quarters, rest = divmod(beats * signature.beat_ticks, PPQ)
    if rest:
        raise ComposerError("a 6/8 tempo must be an even number")  # never rounded silently
    return integer(quarters, 20, 400, "tempo")


def arrange(rhythm, key, tempo_bpm, parts):
    """Build a validated Score from a rhythm and a list of parts.

    Tempos are felt beats per minute: quarters, or dotted quarters in 6/8.
    """
    if type(rhythm) is not Rhythm or type(parts) is not tuple or not parts or any(type(p) is not Part for p in parts):
        raise ComposerError("typed rhythm and parts required")
    _, _, _, scale = key_info(key)
    meter = rhythm.patterns[0].meter
    tones = 4 if rhythm.style == "jazz" else 3
    signature = SIGNATURES[meter]
    bar_ticks, step_base = signature.bar_ticks, signature.bar_ticks // meter
    chords, sections, tempos = [], [], [TempoEvent(0, _quarters(signature, tempo_bpm))]
    drums, bass, harmony, voiced = [], [], [], ()
    for index, part in enumerate(parts):
        pattern = rhythm.pattern(part.kind)
        if part.kind == "Intro" and index != 0 or part.kind == "Ending" and index != len(parts) - 1:
            raise ComposerError("intro must come first and ending last")
        if type(part.degrees) is not tuple or not part.degrees or len(part.degrees) % pattern.bars:
            raise ComposerError("one chord per bar, in whole patterns")
        if len(chords) + len(part.degrees) > 256:
            raise ComposerError("too many bars")
        first = len(chords)
        if part.tempo_bpm is not None:
            quarters = _quarters(signature, part.tempo_bpm)
            if quarters != tempos[-1].bpm:
                if first == 0:
                    tempos.clear()
                tempos.append(TempoEvent(first * bar_ticks, quarters))
        for degree in part.degrees:
            integer(degree, 0, 6, "chord degree")
            chords.append(Chord(len(chords), degree, tuple(scale[(degree + 2 * i) % 7] for i in range(tones))))
        sections.append(Section(part.kind, first, len(part.degrees)))
        step, per_bar = step_base // pattern.steps, meter * pattern.steps
        voicings = []
        for chord in chords[first:]:
            voiced = voicing(chord, voiced)
            voicings.append(voiced)
        for repeat in range(len(part.degrees) // pattern.bars):
            offset = repeat * pattern.bars
            start = (first + offset) * bar_ticks
            for note, grid in pattern.drums:
                drums.extend(Note(note, HITS[c], start + i * step, step - RELEASE)
                             for i, _, c in _spans(grid, HITS))
            for i, size, c in _spans(pattern.bass, BASS):
                bass.append(Note(_bass(chords[first + offset + i // per_bar], c), 90 if i % per_bar == 0 else 78 + 6 * (meter == 6 and 2 * (i % per_bar) == per_bar),
                                 start + i * step, size * step - RELEASE))
            for i, size, c in _spans(pattern.chords, HITS):
                harmony.extend(Note(pitch, HITS[c] - 15, start + i * step, size * step - RELEASE)
                               for pitch in voicings[offset + i // per_bar])
    tracks = tuple(Track(name, channel, program, tuple(sorted(notes, key=note_key)), channel == 9)
                   for name, channel, program, notes in (
                       ("Harmony", 1, rhythm.chord_program, harmony), ("Bass", 2, rhythm.bass_program, bass),
                       ("Drums", 9, 0, drums)) if notes)
    return validate_score(Score(Key(key), signature, len(chords), tuple(tempos), tracks,
                                tuple(chords), tuple(sections), 0, rhythm.style), for_midi=True)


KICK, SNARE, CLOSED_HAT, LOW_TOM, OPEN_HAT, HIGH_TOM, CRASH, RIDE = 36, 38, 42, 45, 46, 50, 49, 51
# GM has no tombak or daf. Congas and tambourine stand in for the low stroke,
# the high stroke and the jingles; this is a sketch, not an authentic sound.
TAMBOURINE, HIGH_STROKE, LOW_STROKE = 54, 62, 64


def _presets():
    beat = "x...x...x...x..."
    pop = (
        Pattern("Intro", drums=((SNARE, "............x.xX"), (CLOSED_HAT, beat)), bass="R---------------"),
        Pattern("Main A", drums=((KICK, "X.......x......."), (SNARE, "....X.......X..."), (CLOSED_HAT, "x.o.x.o.x.o.x.o.")),
                bass="R---..R-5---....", chords="x-------x-------"),
        Pattern("Main B", drums=((KICK, "X..x....x.x....."), (SNARE, "....X.......X..o"), (CLOSED_HAT, "xoxoxoxoxoxoxoxo")),
                bass="R-.RR-8-5-.55-R-", chords="x--x--x-x--x--x-"),
        Pattern("Fill A", drums=((KICK, "X.......x......."), (SNARE, "....X...xxx....."), (LOW_TOM, "..............xX"),
                                 (HIGH_TOM, "...........xxx..")), bass="R---..R-5---....", chords="x-------x-------"),
        Pattern("Break", drums=((KICK, "X..............."),), chords="X---............"),
        Pattern("Ending", bars=2, drums=((KICK, "X.......x.......X..............."),
                                         (CRASH, "................X...............")),
                bass="R-------5-------R---------------", chords="x-------x-------X---------------"),
    )
    shuffle = (
        Pattern("Intro", steps=3, drums=((RIDE, "x..x.ox..x.o"),), bass="R--5--R--5--"),
        Pattern("Main A", steps=3, drums=((KICK, "x.....x....."), (SNARE, "...x.....x.."), (RIDE, "x..x.ox..x.o")),
                bass="R--3--5--3--", chords="..x-....x-.."),
        Pattern("Fill A", steps=3, drums=((SNARE, "x.xx.xxxxxxX"),), bass="R--3--5--3--"),
        Pattern("Ending", steps=3, drums=((CRASH, "X..........."),), bass="R-----------", chords="x-----------"),
    )
    waltz = (
        Pattern("Main A", meter=3, steps=2, drums=((KICK, "X....."), (CLOSED_HAT, "..x.x.")), bass="R-....", chords="..x-x-"),
        Pattern("Main B", meter=3, steps=2, bars=2, drums=((KICK, "X.....x....."), (CLOSED_HAT, "..x.x...x.xx")),
                bass="R-....5-....", chords="..x-x-..x-x-"),
        Pattern("Ending", meter=3, steps=2, drums=((KICK, "X....."),), bass="R-----", chords="x-----"),
    )
    six = (
        Pattern("Intro", meter=6, steps=2, drums=((TAMBOURINE, "x.o.o.x.o.oo"),)),
        Pattern("Main A", meter=6, steps=2, drums=((TAMBOURINE, "x.o.o.x.o.o."), (HIGH_STROKE, "....x.....x."),
                                                 (LOW_STROKE, "X.....x.....")), bass="R---..5---..", chords="....x-....x-"),
        Pattern("Main B", meter=6, steps=2, drums=((KICK, "X.....x....."), (TAMBOURINE, "x.oxo.x.oxo."),
                                                 (HIGH_STROKE, "....x.oo..xo"), (LOW_STROKE, "X.....x.x...")),
                bass="R---R-5---8-", chords="..x-x-..x-x-"),
        Pattern("Fill A", meter=6, steps=2, drums=((TAMBOURINE, "x.....x....."), (HIGH_STROKE, "..xxx.xxxxxX"), (LOW_STROKE, "X...........")),
                bass="R---..5---.."),
        Pattern("Ending", meter=6, steps=2, drums=((TAMBOURINE, "X..........."), (LOW_STROKE, "X.....X.....")),
                bass="R-----R-----", chords="x-----------"),
    )
    return {"pop": Rhythm("Pop 16", "pop", pop, 33, 4), "six-eight": Rhythm("Six Eight", "pop", six, 32, 24), "shuffle": Rhythm("Shuffle", "jazz", shuffle, 32, 0),
            "waltz": Rhythm("Waltz", "classical", waltz, 32, 0)}


PRESETS = MappingProxyType(_presets())
