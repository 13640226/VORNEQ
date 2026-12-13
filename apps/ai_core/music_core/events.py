"""Unified music event model.

MusicEvent      one typed event on a track at an exact MusicTime.
Payloads        closed set of typed payloads (Note, Control, PitchBend, Pressure,
                Program, Marker). Tempo, meter and key are maps on the Score, not
                events, so there is exactly one source of truth for each.
RawMidiEvent    bytes as received from a live port with a monotonic timestamp.
                It is deliberately NOT a MusicEvent payload and a Score rejects it:
                raw input must pass a normalizer and intake first.
"""
import re
from .immutable import ContractMeta, sealed_dataclass

from .errors import CoreError, integer, require
from .ids import display_text, optional_id
from .pitch import NotatedPitch, SoundingPitch
from .time import MusicTime, ZERO, music_time
from .limits import MAX_VOICES_PER_TRACK, MAX_TIME_BASE


@sealed_dataclass
class NoteEvent(metaclass=ContractMeta):
    sounding: SoundingPitch
    duration: MusicTime
    velocity: int
    notated: object = None
    voice_index: int = 0
    articulation_id: object = None
    release_velocity: int = 0

    def __post_init__(self):
        if type(self.sounding) is not SoundingPitch or type(self.duration) is not MusicTime:
            raise CoreError("NOTE_INVALID")
        if self.duration.num == 0:
            raise CoreError("NOTE_ZERO_DURATION")
        if type(self.velocity) is not int or not 1 <= self.velocity <= 127 or (self.notated is not None and type(self.notated) is not NotatedPitch) or type(self.voice_index) is not int or not 0 <= self.voice_index < MAX_VOICES_PER_TRACK:
            raise CoreError("NOTE_INVALID")
        if self.articulation_id is not None:
            optional_id(self.articulation_id, "articulation", "NOTE_INVALID")
        if type(self.release_velocity) is not int or not 0 <= self.release_velocity <= 127:
            raise CoreError("NOTE_INVALID")


@sealed_dataclass
class ControlEvent(metaclass=ContractMeta):
    controller: int
    value: int

    def __post_init__(self):
        integer(self.controller, 0, 119, "CONTROL_INVALID")   # 120-127 are channel-mode messages
        integer(self.value, 0, 127, "CONTROL_INVALID")


@sealed_dataclass
class PitchBendEvent(metaclass=ContractMeta):
    value: int

    def __post_init__(self):
        integer(self.value, -8192, 8191, "PITCH_BEND_INVALID")


@sealed_dataclass
class PressureEvent(metaclass=ContractMeta):
    value: int
    note: object = None          # SoundingPitch for polyphonic pressure, None for channel

    def __post_init__(self):
        integer(self.value, 0, 127, "PRESSURE_INVALID")
        require(self.note is None or type(self.note) is SoundingPitch, "PRESSURE_INVALID")


@sealed_dataclass
class ProgramEvent(metaclass=ContractMeta):
    program: int
    bank_msb: object = None
    bank_lsb: object = None
    voice_id: object = None

    def __post_init__(self):
        integer(self.program, 0, 127, "PROGRAM_INVALID")
        for b in (self.bank_msb, self.bank_lsb):
            if b is not None:
                integer(b, 0, 127, "PROGRAM_INVALID")
        optional_id(self.voice_id, "voice", "PROGRAM_INVALID")


@sealed_dataclass
class MarkerEvent(metaclass=ContractMeta):
    text: str

    def __post_init__(self):
        display_text(self.text, "MARKER_INVALID")


PAYLOAD_TYPES = (NoteEvent, ControlEvent, PitchBendEvent, PressureEvent, ProgramEvent, MarkerEvent)
# Fixed ordering of kinds at the same instant: program/control before notes.
from types import MappingProxyType
PAYLOAD_ORDER = MappingProxyType({ProgramEvent: 0, ControlEvent: 1, PitchBendEvent: 2, PressureEvent: 3, NoteEvent: 4, MarkerEvent: 5})


@sealed_dataclass
class MusicEvent(metaclass=ContractMeta):
    at: MusicTime
    payload: object
    source_sequence: int | None = None

    def __post_init__(self):
        if type(self.at) is not MusicTime:
            raise CoreError("EVENT_INVALID")
        if type(self.payload) not in PAYLOAD_TYPES:
            raise CoreError("EVENT_PAYLOAD_INVALID")
        if self.source_sequence is not None:
            integer(self.source_sequence, 0, 2**63 - 1, "EVENT_SEQUENCE_INVALID")

    def sort_key(self):
        at = self.at.num * (MAX_TIME_BASE // self.at.den)
        if self.source_sequence is not None:
            return (at, 0, self.source_sequence)
        p = self.payload
        k = PAYLOAD_ORDER[type(p)]
        if type(p) is NoteEvent:
            detail = (p.sounding.centicents, p.duration.num * (MAX_TIME_BASE // p.duration.den), p.velocity, p.voice_index)
        elif type(p) is ControlEvent:
            detail = (p.controller, p.value)
        elif type(p) is MarkerEvent:
            detail = (p.text,)
        elif type(p) is ProgramEvent:
            detail = (p.program,)
        else:
            detail = (p.value,)
        return (at, 1, k, detail)

    def end(self):
        if type(self.payload) is NoteEvent:
            return self.at + self.payload.duration
        return self.at


_PORT = re.compile(r"\A[A-Za-z0-9 _.:()#-]{1,64}\Z")
_SESSION = re.compile(r"\A[A-Za-z0-9_-]{8,64}\Z")
_DATA_LENGTH = {0x8: 3, 0x9: 3, 0xA: 3, 0xB: 3, 0xC: 2, 0xD: 2, 0xE: 3}
_SYSTEM_REALTIME = frozenset((0xF8, 0xFA, 0xFB, 0xFC))   # clock, start, continue, stop


@sealed_dataclass
class RawMidiEvent(metaclass=ContractMeta):
    """One complete MIDI 1.0 channel or real-time message. SysEx (0xF0), running
    status and all other system messages are refused at construction."""
    data: bytes
    port_id: str
    session_id: str
    received_ns: int
    source_sequence: int | None = None

    def __post_init__(self):
        if type(self.data) is not bytes or not 1 <= len(self.data) <= 3:
            raise CoreError("RAW_MIDI_INVALID")
        st = self.data[0]
        require(st >= 0x80, "RAW_MIDI_RUNNING_STATUS")
        if st >= 0xF0:
            require(st in _SYSTEM_REALTIME and len(self.data) == 1, "RAW_MIDI_SYSTEM_REFUSED")
        else:
            require(len(self.data) == _DATA_LENGTH[st >> 4], "RAW_MIDI_LENGTH")
            require(all(b < 0x80 for b in self.data[1:]), "RAW_MIDI_DATA")
        if type(self.port_id) is not str or not _PORT.match(self.port_id):
            raise CoreError("RAW_MIDI_INVALID")
        if type(self.session_id) is not str or not _SESSION.match(self.session_id):
            raise CoreError("RAW_MIDI_INVALID")
        integer(self.received_ns, 0, 2**63 - 1, "RAW_MIDI_INVALID")
        if self.source_sequence is not None:
            integer(self.source_sequence, 0, 2**63 - 1, "EVENT_SEQUENCE_INVALID")
