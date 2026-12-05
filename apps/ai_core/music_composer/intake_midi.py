"""Bounded independent SMF structural scanner, strict lab subset."""
from .intake_types import (Structure, require, MAX_TRACKS, MAX_NOTES,
    MAX_EVENTS, MAX_META, MAX_META_BYTES, MAX_TICK, MAX_INPUT)

class Reader:
    def __init__(self, data):
        self.data = memoryview(data)
        self.pos = 0

    def take(self, n):
        require(0 <= n <= len(self.data)-self.pos, "MIDI_TRUNCATED")
        out = self.data[self.pos:self.pos+n]
        self.pos += n
        return out

    def num(self, n):
        return int.from_bytes(self.take(n), "big")

    def vlq(self):
        value = 0
        for i in range(4):
            byte = self.num(1)
            require(not (i == 0 and byte == 128), "MIDI_VLQ")
            value = (value << 7) | (byte & 127)
            if byte < 128:
                return value
        require(False, "MIDI_VLQ")

    def done(self):
        return self.pos == len(self.data)

def scan(data):
    require(type(data) is bytes and 1 <= len(data) <= MAX_INPUT, "INPUT_SIZE_OR_TYPE")
    c = Reader(data)
    require(c.take(4) == b"MThd" and c.num(4) == 6, "MIDI_HEADER")
    fmt, tracks, ppq = c.num(2), c.num(2), c.num(2)
    require(fmt in (0,1) and 1 <= tracks <= MAX_TRACKS and (fmt != 0 or tracks == 1), "MIDI_FORMAT")
    require(1 <= ppq <= 960, "MIDI_DIVISION")
    limit = min(MAX_TICK, 256*4*ppq)
    notes = events = meta = meta_bytes = end = 0
    used_channels = set()
    for i in range(tracks):
        require(c.take(4) == b"MTrk", "MIDI_CHUNK")
        t = Reader(c.take(c.num(4)))
        tick = 0
        active = {}
        local_channels = set()
        programs = set()
        seen_name = False
        seen_meter = seen_key = False
        last_tempo = -1
        eot = False
        while not t.done():
            events += 1
            require(events <= MAX_EVENTS, "MIDI_EVENT_BUDGET")
            tick += t.vlq()
            require(tick <= limit, "MIDI_TICK_BUDGET")
            st = t.num(1)
            if st == 255:
                kind, length = t.num(1), t.vlq()
                meta += 1
                meta_bytes += length
                require(meta <= MAX_META and meta_bytes <= MAX_META_BYTES, "MIDI_META_BUDGET")
                if kind == 47:
                    require(length == 0 and t.done() and not active, "MIDI_EOT")
                    eot = True
                    break
                if kind == 3:
                    require(not seen_name and tick == 0 and 1 <= length <= 40, "MIDI_META_NAME")
                    seen_name = True
                    require(all(32 <= x <= 126 for x in t.take(length)), "MIDI_META_TEXT")
                elif kind == 81:
                    require((fmt == 0 or i == 0) and length == 3 and tick > last_tempo, "MIDI_META_TEMPO")
                    last_tempo = tick
                    require(150000 <= t.num(3) <= 3000000, "MIDI_META_TEMPO")
                elif kind == 88:
                    require((fmt == 0 or i == 0) and not seen_meter and tick == 0 and length == 4, "MIDI_META_METER")
                    seen_meter = True
                    n,d,clock,thirty = t.take(4)
                    require(n in (3,4) and d == 2 and clock == 24 and thirty == 8, "MIDI_META_METER")
                elif kind == 89:
                    require((fmt == 0 or i == 0) and not seen_key and tick == 0 and length == 2, "MIDI_META_KEY")
                    seen_key = True
                    sf,minor = t.take(2)
                    require((sf <= 7 or sf >= 249) and minor in (0,1), "MIDI_META_KEY")
                else:
                    require(False, "MIDI_META_UNSUPPORTED")
                continue
            require((fmt == 0 or i != 0) and st >> 4 in (8,9,12), "MIDI_STATUS_UNSUPPORTED")
            ch = st & 15
            require(ch not in used_channels, "MIDI_CHANNEL_COLLISION")
            local_channels.add(ch)
            if st >> 4 == 12:
                require(tick == 0 and ch not in programs and t.num(1) <= 127, "MIDI_PROGRAM")
                programs.add(ch)
                continue
            pitch,velocity = t.num(1),t.num(1)
            require(pitch <= 127 and velocity <= 127, "MIDI_NOTE_DATA")
            k = (ch,pitch)
            if st >> 4 == 9 and velocity:
                require(k not in active, "MIDI_NOTE_OVERLAP")
                notes += 1
                require(notes <= MAX_NOTES, "MIDI_NOTE_BUDGET")
                active[k] = tick
            else:
                require(k in active and tick > active[k], "MIDI_NOTE_PAIR")
                del active[k]
        require(eot, "MIDI_EOT")
        used_channels.update(local_channels)
        end = max(end,tick)
    require(c.done() and notes > 0, "MIDI_TRAILING_OR_EMPTY")
    return Structure("midi",tracks,notes,events,end,ppq)
