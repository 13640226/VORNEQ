"""Score, tracks, arrangement sections, harmony and immutable score versions.

Track source of truth:
  AUTHORED   written/edited score content is the truth (composer, piano roll)
  PERFORMED  a recorded performance is the truth (live capture after normalizing)
  DERIVED    a computed view of another track; it names its parent and is never
             edited directly. Derivation chains are acyclic.
"""
import hashlib
from .immutable import ContractMeta, sealed_dataclass

from .automation import lanes
from .errors import CoreError, boolean, integer, require, tuple_of
from .events import MusicEvent, NoteEvent, RawMidiEvent
from .ids import ascii_label, display_text, optional_id, record_id, slug
from .limits import (MAX_AUTOMATION_LANES, MAX_AUTOMATION_POINTS, MAX_EVENTS, MAX_HARMONY,
                     MAX_METADATA, MAX_NOTES, MAX_SECTIONS, MAX_TRACKS)
from .ownership import Provenance, metadata
from .time import KeyMap, MeterMap, MusicTime, TempoMap, ZERO, music_time, policy

SCHEMA_VERSION = "music-core-v2/2"
SOURCES_OF_TRUTH = ("AUTHORED", "PERFORMED", "DERIVED")


@sealed_dataclass
class InstrumentAssignment(metaclass=ContractMeta):
    channel: object = None
    program: object = None
    bank_msb: object = None
    bank_lsb: object = None
    percussion: bool = False
    voice_id: object = None

    def __post_init__(self):
        if self.channel is not None:
            integer(self.channel, 0, 15, "INSTRUMENT_ASSIGNMENT_INVALID")
        for b in (self.program, self.bank_msb, self.bank_lsb):
            if b is not None:
                integer(b, 0, 127, "INSTRUMENT_ASSIGNMENT_INVALID")
        boolean(self.percussion, "INSTRUMENT_ASSIGNMENT_INVALID")
        optional_id(self.voice_id, "voice", "INSTRUMENT_ASSIGNMENT_INVALID")


@sealed_dataclass
class Track(metaclass=ContractMeta):
    track_id: str
    name: str
    role_id: str
    source_of_truth: str
    instrument: InstrumentAssignment
    events: tuple
    automation: tuple = ()
    derived_from: object = None
    provenance: object = None

    def __post_init__(self):
        slug(self.track_id, "TRACK_INVALID")
        ascii_label(self.name, "TRACK_INVALID")
        record_id(self.role_id, "role", "TRACK_INVALID")
        require(type(self.source_of_truth) is str and self.source_of_truth in SOURCES_OF_TRUTH, "TRACK_SOURCE_OF_TRUTH")
        require(type(self.instrument) is InstrumentAssignment, "TRACK_INVALID")
        if type(self.events) is not tuple or len(self.events) > MAX_EVENTS:
            raise CoreError("TRACK_EVENT_BUDGET")
        for e in self.events:
            if type(e) is RawMidiEvent:
                raise CoreError("TRACK_RAW_MIDI_REFUSED")
            if type(e) is not MusicEvent:
                raise CoreError("TRACK_INVALID")
        lanes(self.automation, MAX_AUTOMATION_LANES)
        if self.source_of_truth == "DERIVED":
            slug(self.derived_from, "TRACK_DERIVED_PARENT")
            require(self.derived_from != self.track_id, "TRACK_DERIVED_PARENT")
        else:
            require(self.derived_from is None, "TRACK_DERIVED_PARENT")
        require(self.provenance is None or type(self.provenance) is Provenance, "TRACK_INVALID")
        if self.source_of_truth == "PERFORMED":
            require(self.provenance is not None and self.provenance.source_kind == "LIVE_PERFORMANCE",
                    "TRACK_PERFORMED_PROVENANCE")


@sealed_dataclass
class ArrangementSection(metaclass=ContractMeta):
    """A span of the score with a registry section kind (INTRO, MAIN, FILL,
    BREAK, ENDING, BUILD_UP, DROP, BREAKDOWN, a Persian gusheh, ...)."""
    section_id: str
    kind_id: str
    start: MusicTime
    length: MusicTime
    label: str = ""
    variant: str = ""

    def __post_init__(self):
        slug(self.section_id, "SECTION_INVALID")
        record_id(self.kind_id, "section", "SECTION_INVALID")
        music_time(self.start, "SECTION_INVALID")
        music_time(self.length, "SECTION_INVALID")
        require(self.length != ZERO, "SECTION_INVALID")
        ascii_label(self.label, "SECTION_INVALID", allow_empty=True)
        require(type(self.variant) is str, "SECTION_INVALID")
        if self.variant:
            slug(self.variant, "SECTION_INVALID")

    def end(self):
        return self.start + self.length


@sealed_dataclass
class ChordSymbol(metaclass=ContractMeta):
    """Harmony timeline entry. `pitch_classes` keeps source order (root first);
    `degree` is the scale degree when known (C01 diatonic harmony)."""
    at: MusicTime
    duration: MusicTime
    pitch_classes: tuple
    degree: object = None
    label: str = ""

    def __post_init__(self):
        music_time(self.at, "CHORD_INVALID")
        music_time(self.duration, "CHORD_INVALID")
        require(self.duration != ZERO, "CHORD_INVALID")
        tuple_of(self.pitch_classes, int, 12, "CHORD_INVALID", 1)
        for pc in self.pitch_classes:
            integer(pc, 0, 11, "CHORD_INVALID")
        require(len(set(self.pitch_classes)) == len(self.pitch_classes), "CHORD_INVALID")
        if self.degree is not None:
            integer(self.degree, 0, 11, "CHORD_INVALID")
        ascii_label(self.label, "CHORD_INVALID", allow_empty=True)


@sealed_dataclass
class Score(metaclass=ContractMeta):
    title: str
    provenance: Provenance
    length: MusicTime
    tempo_map: TempoMap
    meter_map: MeterMap
    key_map: KeyMap
    tracks: tuple
    sections: tuple = ()
    harmony: tuple = ()
    genre_ids: tuple = ()
    style_id: object = None
    tuning_id: object = None
    time_policy_id: str = "rational-20160"
    metadata: tuple = ()
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self):
        validate_score(self)


def _check_time(t, end, pol, code):
    require(t.conforms(pol), "TIME_POLICY_VIOLATION")
    require(t <= end, code)


def validate_score(s):
    """Whole-score contract check. Bounded: O(events log events)."""
    require(type(s) is Score, "SCORE_INVALID")
    require(type(s.schema_version) is str and s.schema_version == SCHEMA_VERSION, "SCORE_SCHEMA_VERSION")
    display_text(s.title, "SCORE_INVALID")
    require(type(s.provenance) is Provenance, "SCORE_INVALID")
    pol = policy(s.time_policy_id)
    music_time(s.length, "SCORE_INVALID")
    require(s.length != ZERO and s.length.conforms(pol), "SCORE_LENGTH")
    require(type(s.tempo_map) is TempoMap and type(s.meter_map) is MeterMap and type(s.key_map) is KeyMap, "SCORE_INVALID")
    for m in (s.tempo_map, s.meter_map, s.key_map):
        for p in m.points:
            _check_time(p.at, s.length, pol, "SCORE_MAP_BEYOND_END")
            require(p.at < s.length, "SCORE_MAP_BEYOND_END")
    tuple_of(s.genre_ids, str, 8, "SCORE_INVALID")
    for g in s.genre_ids:
        record_id(g, "genre", "SCORE_INVALID")
    require(list(s.genre_ids) == sorted(set(s.genre_ids)), "SCORE_INVALID")
    optional_id(s.style_id, "style", "SCORE_INVALID")
    optional_id(s.tuning_id, "tuning", "SCORE_INVALID")
    metadata(s.metadata, MAX_METADATA)

    tuple_of(s.sections, ArrangementSection, MAX_SECTIONS, "SCORE_SECTIONS_INVALID")
    prev_end = ZERO
    sids = set()
    for sec in s.sections:
        require(sec.section_id not in sids, "SCORE_SECTION_DUPLICATE")
        sids.add(sec.section_id)
        _check_time(sec.start, s.length, pol, "SCORE_SECTION_RANGE")
        require(prev_end <= sec.start, "SCORE_SECTION_OVERLAP")
        prev_end = sec.end()
        _check_time(prev_end, s.length, pol, "SCORE_SECTION_RANGE")

    tuple_of(s.harmony, ChordSymbol, MAX_HARMONY, "SCORE_HARMONY_INVALID")
    prev_end = ZERO
    for ch in s.harmony:
        _check_time(ch.at, s.length, pol, "SCORE_HARMONY_RANGE")
        require(prev_end <= ch.at, "SCORE_HARMONY_OVERLAP")
        prev_end = ch.at + ch.duration
        _check_time(prev_end, s.length, pol, "SCORE_HARMONY_RANGE")

    tuple_of(s.tracks, Track, MAX_TRACKS, "SCORE_TRACKS_INVALID", 1)
    ids = [t.track_id for t in s.tracks]
    require(len(set(ids)) == len(ids), "SCORE_TRACK_DUPLICATE")
    names = [t.name for t in s.tracks]
    require(len(set(names)) == len(names), "SCORE_TRACK_DUPLICATE")
    by_id = {t.track_id: t for t in s.tracks}
    notes = events = autopoints = 0
    for t in s.tracks:
        if t.source_of_truth == "DERIVED":
            require(t.derived_from in by_id, "TRACK_DERIVED_PARENT")
        events += len(t.events)
        require(events <= MAX_EVENTS, "SCORE_EVENT_BUDGET")
        previous_at = -1
        previous_event = None
        previous_sequence = None
        seen_sequences = set()
        active = {}
        base = pol.base
        length_grid = s.length.num * (base // s.length.den)
        for e in t.events:
            seq = e.source_sequence
            p = e.payload
            if seq is not None:
                require(seq not in seen_sequences, "TRACK_SEQUENCE_DUPLICATE")
                seen_sequences.add(seq)
                if t.source_of_truth == "PERFORMED":
                    require(previous_sequence is None or previous_sequence < seq, "TRACK_SEQUENCE_ORDER")
                previous_sequence = seq
            elif t.source_of_truth == "PERFORMED":
                raise CoreError("TRACK_SEQUENCE_REQUIRED")
            pos = e.at
            if base % pos.den:
                raise CoreError("TIME_POLICY_VIOLATION")
            at = pos.num * (base // pos.den)
            if at < previous_at:
                raise CoreError("TRACK_EVENT_ORDER")
            if at == previous_at:
                # Only ties require the full canonical event comparison.
                if (seq is not None or previous_event.source_sequence is not None
                    or type(p) is not NoteEvent or type(previous_event.payload) is not NoteEvent):
                    require(seq is not None and previous_event.source_sequence is not None,
                            "TRACK_SEQUENCE_REQUIRED")
                require(previous_event.sort_key() < e.sort_key(), "TRACK_EVENT_ORDER")
            previous_at, previous_event = at, e
            if at >= length_grid:
                raise CoreError("TRACK_EVENT_RANGE")
            if type(p) is NoteEvent:
                notes += 1
                if notes > MAX_NOTES:
                    raise CoreError("SCORE_NOTE_BUDGET")
                duration = p.duration
                if base % duration.den:
                    raise CoreError("TIME_POLICY_VIOLATION")
                end = at + duration.num * (base // duration.den)
                if end > length_grid:
                    raise CoreError("TRACK_EVENT_RANGE")
                key = (p.voice_index, p.sounding.numerator, p.sounding.denominator)
                last = active.get(key, -1)
                if last > at:
                    raise CoreError("TRACK_NOTE_OVERLAP")
                active[key] = end
        for lane in t.automation:
            autopoints += len(lane.points)
            require(autopoints <= MAX_AUTOMATION_POINTS, "SCORE_AUTOMATION_BUDGET")
            for pnt in lane.points:
                _check_time(pnt.at, s.length, pol, "AUTOMATION_RANGE")
    # Derivation chains must be acyclic.
    for t in s.tracks:
        seen = {t.track_id}
        cur = t
        while cur.source_of_truth == "DERIVED":
            require(cur.derived_from not in seen, "TRACK_DERIVED_CYCLE")
            seen.add(cur.derived_from)
            cur = by_id[cur.derived_from]
    return s


def note_count(score):
    return sum(1 for t in score.tracks for e in t.events if type(e.payload) is NoteEvent)


@sealed_dataclass
class ScoreVersion(metaclass=ContractMeta):
    """Immutable, content-addressed snapshot: version_id = SHA-256 of the
    canonical serialization of the score plus its parent version id."""
    version_id: str
    parent_id: object
    score: Score

    def __post_init__(self):
        require(type(self.score) is Score, "SCORE_VERSION_INVALID")
        for v in (self.version_id, self.parent_id):
            if v is not None and (type(v) is not str or len(v) != 64 or any(c not in "0123456789abcdef" for c in v)):
                raise CoreError("SCORE_VERSION_INVALID")
        require(self.version_id is not None, "SCORE_VERSION_INVALID")
        require(self.version_id == version_digest(self.score, self.parent_id), "SCORE_VERSION_MISMATCH")
        require(self.parent_id != self.version_id, "SCORE_VERSION_INVALID")


def version_digest(score, parent_id=None):
    from .serialize import update_digest
    h = hashlib.sha256()
    h.update(b"vorneq-score-version\x00")
    h.update((parent_id or "").encode("ascii"))
    h.update(b"\x00")
    update_digest(h, score)
    return h.hexdigest()


def new_version(score, parent=None):
    require(parent is None or type(parent) is ScoreVersion, "SCORE_VERSION_INVALID")
    pid = None if parent is None else parent.version_id
    return ScoreVersion(version_digest(score, pid), pid, score)
