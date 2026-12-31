"""C02A bounded streaming reader for the generated SMF subset only.

No general MIDI import. An already validated trusted Score supplies exact
event cardinality and semantics. No attacker-controlled metadata collection,
note list, sort, or chunk copy. Existing canonical C01 output is unchanged.
"""
import hashlib
from .models import PPQ, MAX_BYTES, MAX_TRACKS, validate_score
from .scales import key_info
from .errors import MidiError


class Cursor:
    def __init__(self, data):
        self.data = memoryview(data)
        self.pos = 0

    def read(self, n):
        if type(n) is not int or n < 0 or n > len(self.data)-self.pos:
            raise MidiError("truncated chunk/event")
        out = self.data[self.pos:self.pos+n]
        self.pos += n
        return out

    def number(self, n):
        return int.from_bytes(self.read(n), "big")

    def vlq(self):
        v = 0
        for i in range(4):
            b = self.number(1)
            if i == 0 and b == 128:
                raise MidiError("noncanonical VLQ")
            v = (v << 7) | (b & 127)
            if b < 128:
                return v
        raise MidiError("VLQ exceeds four bytes")

    def done(self):
        return self.pos == len(self.data)


def _meta(c, kind, expected, delta):
    # Compare tag, tick and length before touching its payload.
    if c.vlq() != delta or c.number(1) != 255 or c.number(1) != kind:
        raise MidiError("unexpected meta event or tick")
    if c.vlq() != len(expected):
        raise MidiError("unexpected meta length")
    if c.read(len(expected)) != expected:
        raise MidiError("meta payload mismatch")


def _finish(c, end_delta):
    _meta(c, 0x2f, b"", end_delta)
    if not c.done():
        raise MidiError("trailing track events")


def _chunk(c, maximum):
    if c.read(4) != b"MTrk":
        raise MidiError("missing track chunk")
    n = c.number(4)
    if n > maximum:
        raise MidiError("track byte budget exceeded")
    return Cursor(c.read(n))


def _conductor(c, score):
    # Maximum per event = 4-byte delta + 3-byte short meta prefix + payload.
    # No allocation based on declared chunk length (memoryview only).
    limit = (7 + len(b"Conductor")) + (7 + 4) + (7 + 2) + 10*len(score.tempos) + 7
    t = _chunk(c, limit)
    _, minor, sf, _ = key_info(score.key.name)
    _meta(t, 3, b"Conductor", 0)
    _meta(t, 0x58, bytes((6, 3, 36, 8) if score.meter.denominator == 8 else (score.meter.numerator, 2, 24, 8)), 0)
    _meta(t, 0x59, bytes((sf % 256, int(minor))), 0)
    last = 0
    for tempo in score.tempos:
        us = (60000000 + tempo.bpm//2)//tempo.bpm
        _meta(t, 0x51, us.to_bytes(3, "big"), tempo.tick-last)
        last = tempo.tick
    _finish(t, score.end_tick-last)


def _music(c, track, end):
    name = track.name.encode("ascii")
    # Per note: exactly two channel events, at most seven bytes each.
    # Program change: at most six bytes; EOT: at most seven bytes.
    limit = 7+len(name)+(0 if track.percussion else 6)+14*len(track.notes)+7
    t = _chunk(c, limit)
    _meta(t, 3, name, 0)
    if not track.percussion:
        if t.vlq() != 0 or t.number(1) != 0xc0|track.channel or t.number(1) != track.program:
            raise MidiError("program event mismatch")
    tick = 0
    previous = (-1,-1,-1)
    next_note = 0
    active = {}
    # Exactly two events for every validated Score note. Only 128 distinct
    # pitches can be active on this track's single MIDI channel.
    for _ in range(2*len(track.notes)):
        tick += t.vlq()
        if tick > end:
            raise MidiError("event beyond score")
        status = t.number(1)
        if status not in (0x80|track.channel, 0x90|track.channel):
            raise MidiError("unexpected channel event")
        pitch = t.number(1)
        velocity = t.number(1)
        if pitch > 127 or velocity > 127:
            raise MidiError("invalid note data")
        if status & 0xf0 == 0x90:
            if next_note >= len(track.notes) or pitch in active:
                raise MidiError("unexpected note-on")
            note = track.notes[next_note]
            if (tick,pitch,velocity) != (note.start_tick,note.pitch,note.velocity):
                raise MidiError("note-on semantic mismatch")
            active[pitch] = note
            next_note += 1
            order = (tick,3,pitch)
        else:
            note = active.get(pitch)
            if note is None or velocity != 0 or tick != note.start_tick+note.dur_tick:
                raise MidiError("note-off semantic mismatch")
            del active[pitch]
            order = (tick,2,pitch)
        if order <= previous:
            raise MidiError("noncanonical event ordering")
        previous = order
    if next_note != len(track.notes) or active:
        raise MidiError("missing note or unpaired note")
    _finish(t,end-tick)


def validate_midi(data, score):
    # Invalid byte types and oversized inputs fail before Score validation.
    if type(data) is not bytes or not 14 <= len(data) <= MAX_BYTES:
        raise MidiError("invalid byte budget")
    validate_score(score, for_midi=True)
    c = Cursor(data)
    if c.read(4) != b"MThd" or c.number(4) != 6 or c.number(2) != 1:
        raise MidiError("not a Type 1 SMF")
    n = c.number(2)
    if n != len(score.tracks)+1 or not 2 <= n <= MAX_TRACKS+1 or c.number(2) != PPQ:
        raise MidiError("header mismatch")
    _conductor(c,score)
    for track in score.tracks:
        _music(c,track,score.end_tick)
    if not c.done():
        raise MidiError("trailing data")
    return {"format":1,"ppq":PPQ,"tracks":n,"notes":sum(len(t.notes) for t in score.tracks),
            "end_tick":score.end_tick,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
