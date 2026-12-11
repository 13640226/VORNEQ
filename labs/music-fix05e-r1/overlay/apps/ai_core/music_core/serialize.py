"""Deterministic canonical serialization and hashing.

Format: UTF-8 JSON, sorted keys, no whitespace, no floats, NFC strings only.
Every contract object is {"@": <closed type name>, "f": [positional fields]}.
Decoding accepts only the canonical byte form: after rebuilding (which re-runs
every contract validator) the object is re-encoded and must equal the input.
"""
import hashlib
import io
import json
import re
import sys
import unicodedata
from dataclasses import fields, is_dataclass
from types import MappingProxyType

from . import automation, events, ownership, pitch, registry, score, sequencer, time
from .errors import CoreError, require
from .limits import (MAX_JSON_DEPTH, MAX_SERIALIZED_BYTES, MAX_EVENTS, MAX_TRACKS,
                     MAX_AUTOMATION_POINTS, MAX_AUTOMATION_LANES, MAX_SECTIONS,
                     MAX_HARMONY, MAX_REGISTRY_RECORDS, MAX_TEMPO_POINTS,
                     MAX_METER_POINTS, MAX_KEY_POINTS, MAX_TUNING_ENTRIES,
                     MAX_STEPS, MAX_LOCKS_PER_STEP, MAX_DECODE_CHARGE,
                     DECODE_VALUE_CHARGE, DECODE_PLAIN_NOTE_CHARGE,
                     DECODE_STRING_CHAR_CHARGE)

FORMAT = "vorneq-music-core"
FORMAT_VERSION = 2

_TYPES = (
    time.TimePolicy, time.MusicTime, time.TempoPoint, time.TempoMap, time.MeterPoint, time.MeterMap,
    time.KeyPoint, time.KeyMap, time.SyncPoint,
    pitch.SoundingPitch, pitch.NotatedPitch, pitch.TuningEntry, pitch.TuningProfile,
    events.NoteEvent, events.ControlEvent, events.PitchBendEvent, events.PressureEvent,
    events.ProgramEvent, events.MarkerEvent, events.MusicEvent,
    automation.AutomationTarget, automation.AutomationPoint, automation.AutomationLane,
    sequencer.ParameterLock, sequencer.Step, sequencer.StepPattern,
    ownership.OwnerRef, ownership.Provenance,
    score.InstrumentAssignment, score.Track, score.ArrangementSection, score.ChordSymbol, score.Score,
    score.ScoreVersion,
    registry.RecordMeta, registry.GenreProfile, registry.GrooveProfile, registry.ModeProfile,
    registry.SectionKind, registry.TrackRole, registry.StyleRole, registry.StyleSection,
    registry.StyleProfile, registry.VoiceFamily, registry.Instrument, registry.ArticulationSpec,
    registry.VoiceProfile, registry.LicenseRecord, registry.UsagePolicy, registry.SoundSourceIdentity,
    registry.SysexTemplate, registry.DeviceCapability,
)
TYPES = MappingProxyType({t.__name__: t for t in _TYPES})
_FIELDS = MappingProxyType({t: tuple(f.name for f in fields(t)) for t in _TYPES})
REGISTRY_TAG = "Registry"
_INT_LIMIT = 2**63


_ESC = json.encoder.encode_basestring          # same escaping as json.dumps(ensure_ascii=False)
_PREFIX = MappingProxyType({t: '{"@":"%s","f":[' % t.__name__ for t in _TYPES})


class _BoundedOutput:
    """BytesIO avoids a separate full bytearray-to-bytes conversion on CPython."""
    __slots__ = ("data", "size")
    def __init__(self):
        self.data = io.BytesIO()
        self.size = 0

    def append(self, text):
        try:
            raw = text.encode("utf-8")
        except UnicodeEncodeError:
            raise CoreError("SERIAL_ENCODING") from None
        self.append_plain_bytes(raw)

    def append_plain_bytes(self, raw):
        require(self.size + len(raw) <= MAX_SERIALIZED_BYTES, "SERIAL_SIZE")
        self.data.write(raw)
        self.size += len(raw)

    def finish(self):
        return self.data.getvalue()


class _StreamOutput:
    """Fixed-size pending buffer; single large token encoding is separate."""
    __slots__ = ("sink", "size", "buffer")
    CHUNK = 65536

    def __init__(self, sink):
        self.sink, self.size, self.buffer = sink, 0, bytearray()

    def append(self, text):
        try:
            raw = text.encode("utf-8")
        except UnicodeEncodeError:
            raise CoreError("SERIAL_ENCODING") from None
        self.append_plain_bytes(raw)

    def append_plain_bytes(self, raw):
        require(self.size + len(raw) <= MAX_SERIALIZED_BYTES, "SERIAL_SIZE")
        self.size += len(raw)
        # Common small token: avoid constructing a memoryview per note.
        room = self.CHUNK - len(self.buffer)
        if len(raw) <= room:
            self.buffer.extend(raw)
            if len(self.buffer) == self.CHUNK:
                self.finish()
            return
        view = memoryview(raw)
        pos = 0
        while pos < len(view):
            n = min(self.CHUNK - len(self.buffer), len(view) - pos)
            self.buffer.extend(view[pos:pos+n])
            pos += n
            if len(self.buffer) == self.CHUNK:
                self.finish()

    def finish(self):
        if self.buffer:
            chunk = bytes(self.buffer)
            count = self.sink.write(chunk)
            if type(count) is not int or count != len(chunk):
                raise OSError("canonical sink short write")
            self.buffer.clear()


def _fast_plain_note(v, depth, out, prefix=""):
    if type(v) is not events.MusicEvent:
        return False
    p = v.payload
    if type(p) is not events.NoteEvent:
        return False
    if p.notated is not None or p.articulation_id is not None:
        return False
    a, d, x = v.at, p.duration, p.sounding
    if type(a) is not time.MusicTime or type(d) is not time.MusicTime or type(x) is not pitch.SoundingPitch:
        return False
    if depth + 2 >= MAX_JSON_DEPTH:
        raise CoreError("SERIAL_DEPTH")
    an, ad, xn, xd, dn, dd, vel, vi, rv = (
        a.num, a.den, x.numerator, x.denominator, d.num, d.den,
        p.velocity, p.voice_index, p.release_velocity)
    if not (type(an) is int and -_INT_LIMIT < an < _INT_LIMIT
            and type(ad) is int and -_INT_LIMIT < ad < _INT_LIMIT
            and type(xn) is int and -_INT_LIMIT < xn < _INT_LIMIT
            and type(xd) is int and -_INT_LIMIT < xd < _INT_LIMIT
            and type(dn) is int and -_INT_LIMIT < dn < _INT_LIMIT
            and type(dd) is int and -_INT_LIMIT < dd < _INT_LIMIT
            and type(vel) is int and -_INT_LIMIT < vel < _INT_LIMIT
            and type(vi) is int and -_INT_LIMIT < vi < _INT_LIMIT
            and type(rv) is int and -_INT_LIMIT < rv < _INT_LIMIT):
        raise CoreError("SERIAL_INT_RANGE")
    seq = v.source_sequence
    if seq is not None:
        require(type(seq) is int and 0 <= seq < _INT_LIMIT, "SERIAL_INT_RANGE")
    if prefix in ('', ',') and (type(out) in (_BoundedOutput, _HashOutput, _StreamOutput)):
        raw = _PLAIN_BYTES_PREFIX_TEMPLATE % (
            b"," if prefix else b"", an, ad, xn, xd, dn, dd, vel, vi, rv,
            b"null" if seq is None else str(seq).encode("ascii"))
        out.append_plain_bytes(raw)
        return True
    seq_text = "null" if seq is None else str(seq)
    out.append(_PLAIN_TEXT_PREFIX_TEMPLATE %
               (prefix, an, ad, xn, xd, dn, dd, vel, vi, rv, seq_text))
    return True


def _emit(v, depth, out):
    """Stream canonical JSON text pieces (no intermediate object tree)."""
    t = type(v)
    if v is None:
        out.append("null")
    elif t is bool:
        out.append("true" if v else "false")
    elif t is int:
        require(-_INT_LIMIT < v < _INT_LIMIT, "SERIAL_INT_RANGE")
        out.append(str(v))
    elif t is str:
        require(unicodedata.is_normalized("NFC", v), "SERIAL_NOT_NFC")
        out.append(_ESC(v))
    else:
        require(depth < MAX_JSON_DEPTH, "SERIAL_DEPTH")
        compare = type(out) is _CompareOutput
        if compare and depth > out.max_depth:
            out.max_depth = depth
        if t is tuple:
            out.append("[")
            prefix = ""
            child_depth = depth + 1
            plain = False
            for x in v:
                if type(x) is events.MusicEvent and _fast_plain_note(x, child_depth, out, prefix):
                    plain = True
                    prefix = ","
                    continue
                if prefix:
                    out.append(prefix)
                _emit(x, child_depth, out)
                prefix = ","
            if compare and plain and child_depth + 2 > out.max_depth:
                out.max_depth = child_depth + 2
            out.append("]")
        elif t in _PREFIX:
            if t is events.MusicEvent and _fast_plain_note(v, depth, out):
                if compare and depth + 2 > out.max_depth:
                    out.max_depth = depth + 2
                return
            out.append(_PREFIX[t])
            first = True
            for name in _FIELDS[t]:
                if not first:
                    out.append(",")
                first = False
                _emit(getattr(v, name), depth + 1, out)
            out.append("]}")
        elif t is registry.Registry:
            out.append('{"@":"%s","f":[' % REGISTRY_TAG)
            _emit(tuple(v.get(rid) for rid in v.ids()), depth + 1, out)
            out.append("]}")
        else:
            raise CoreError("SERIAL_TYPE_REFUSED")


def dumps(obj):
    """Canonical bytes for any contract object (or tuple of them)."""
    out = _BoundedOutput()
    out.append('{"format":"%s","root":' % FORMAT)
    _emit(obj, 0, out)
    out.append(',"version":%d}' % FORMAT_VERSION)
    return out.finish()


def write_canonical(obj, sink):
    """Write exact canonical bytes into a PRIVATE staging sink.

    The caller owns the sink, durability and publication. On ANY exception
    the staged output is invalid and must be discarded; partial bytes are
    never an accepted artifact. Does not close, flush, seek or publish.
    Returns the number of bytes only after successful complete encoding.
    """
    out = _StreamOutput(sink)
    out.append('{"format":"%s","root":' % FORMAT)
    _emit(obj, 0, out)
    out.append(',"version":%d}' % FORMAT_VERSION)
    out.finish()
    return out.size


def _no_float(_):
    raise CoreError("SERIAL_FLOAT_REFUSED")


def _pairs(pairs):
    keys = [k for k, _ in pairs]
    require(len(set(keys)) == len(keys), "SERIAL_DUPLICATE_KEY")
    d = dict(pairs)
    require(set(d) in ({"@", "f"}, {"format", "version", "root"}), "SERIAL_SHAPE")
    return d


def _decode(v, depth=0):
    require(depth <= 2 * MAX_JSON_DEPTH + 4, "SERIAL_DEPTH")
    t = type(v)
    if v is None or t in (bool, int, str):
        if t is int:
            require(-_INT_LIMIT < v < _INT_LIMIT, "SERIAL_INT_RANGE")
        return v
    if t is list:
        return tuple(_decode(x, depth + 1) for x in v)
    if t is dict and "@" in v:
        tag, vals = v["@"], v["f"]
        require(type(tag) is str and type(vals) is list, "SERIAL_SHAPE")
        if tag == REGISTRY_TAG:
            require(len(vals) == 1 and type(vals[0]) is list, "SERIAL_SHAPE")
            return registry.Registry(tuple(_decode(x, depth + 2) for x in vals[0]))
        cls = TYPES.get(tag)
        require(cls is not None, "SERIAL_TYPE_REFUSED")
        require(len(vals) == len(_FIELDS[cls]), "SERIAL_SHAPE")
        try:
            return cls(*[_decode(x, depth + 1) for x in vals])
        except CoreError:
            raise
        except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
            raise CoreError("SERIAL_CONSTRUCT") from None
    raise CoreError("SERIAL_SHAPE")


def _loads_reference(data):
    """Rebuild and fully re-validate; only canonical bytes are accepted."""
    require(type(data) is bytes and 1 <= len(data) <= MAX_SERIALIZED_BYTES, "SERIAL_SIZE")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise CoreError("SERIAL_ENCODING") from None
    try:
        doc = json.loads(text, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_float)
    except CoreError:
        raise
    except (ValueError, RecursionError):
        raise CoreError("SERIAL_SYNTAX") from None
    require(type(doc) is dict and doc.get("format") == FORMAT and doc.get("version") == FORMAT_VERSION
            and type(doc.get("version")) is int, "SERIAL_FORMAT")
    obj = _decode(doc["root"])
    del doc, text
    require(dumps(obj) == data, "SERIAL_NOT_CANONICAL")
    return obj

class _HashOutput:
    __slots__ = ("hash", "size", "buffer")
    def __init__(self, h):
        self.hash, self.size, self.buffer = h, 0, bytearray()

    def append(self, text):
        try:
            raw = text.encode("utf-8")
        except UnicodeEncodeError:
            raise CoreError("SERIAL_ENCODING") from None
        self.size += len(raw)
        require(self.size <= MAX_SERIALIZED_BYTES, "SERIAL_SIZE")
        self.buffer.extend(raw)
        if len(self.buffer) >= 65536:
            self.hash.update(self.buffer)
            self.buffer.clear()

    def append_plain_bytes(self, raw):
        self.size += len(raw)
        require(self.size <= MAX_SERIALIZED_BYTES, "SERIAL_SIZE")
        self.buffer.extend(raw)
        if len(self.buffer) >= 65536:
            self.hash.update(self.buffer)
            self.buffer.clear()

    def finish(self):
        self.hash.update(self.buffer)
        self.buffer.clear()


def update_digest(h, obj):
    """Feed canonical bytes into caller's hash, without retaining full output."""
    out = _HashOutput(h)
    out.append('{"format":"%s","root":' % FORMAT)
    _emit(obj, 0, out)
    out.append(',"version":%d}' % FORMAT_VERSION)
    out.finish()


class _CompareOutput:
    __slots__ = ("text", "pos", "max_depth")
    def __init__(self, text):
        self.text, self.pos, self.max_depth = text, 0, 0

    def append(self, text):
        if not self.text.startswith(text, self.pos):
            raise CoreError("SERIAL_NOT_CANONICAL")
        self.pos += len(text)


# Integer tokens are canonical ASCII, bounded to 19 digits before conversion.
_NUMBER = re.compile(r"(?:0|-?[1-9][0-9]{0,18})")
_TAG = re.compile(r'[A-Za-z][A-Za-z0-9]{0,63}')
# A fixed grammar, not a permissive JSON regex. No unbounded repetition.
_N = r'(0|-?[1-9][0-9]{0,18})'
_PLAIN_TEMPLATE = ('{"@":"MusicEvent","f":[{"@":"MusicTime","f":[%d,%d]},'
                   '{"@":"NoteEvent","f":[{"@":"SoundingPitch","f":[%d,%d]},'
                   '{"@":"MusicTime","f":[%d,%d]},%d,null,%d,null,%d]},%s]}')
_PLAIN_TEXT_PREFIX_TEMPLATE = "%s" + _PLAIN_TEMPLATE
_PLAIN_BYTES_PREFIX_TEMPLATE = _PLAIN_TEXT_PREFIX_TEMPLATE.encode("ascii")
_parts = _PLAIN_TEMPLATE.split("%d")
_PLAIN = re.compile(_N.join(re.escape(x) for x in _parts).replace(re.escape("%s"), r"(null|0|[1-9][0-9]{0,18})"))


# Per-field limits mirror existing constructors. Generic tuples retain format 2.
_ARRAY_LIMITS = MappingProxyType({
    ("Track", 5): (MAX_EVENTS, "TRACK_EVENT_BUDGET"),
    ("Track", 6): (MAX_AUTOMATION_LANES, "AUTOMATION_LANE_BUDGET"),
    ("Score", 6): (MAX_TRACKS, "SCORE_TRACKS_INVALID"),
    ("Score", 7): (MAX_SECTIONS, "SCORE_SECTIONS_INVALID"),
    ("Score", 8): (MAX_HARMONY, "SCORE_HARMONY_INVALID"),
    ("Registry", 0): (MAX_REGISTRY_RECORDS, "REGISTRY_BUDGET"),
    ("AutomationLane", 2): (MAX_AUTOMATION_POINTS, "AUTOMATION_LANE_INVALID"),
    ("TempoMap", 0): (MAX_TEMPO_POINTS, "TEMPO_MAP_INVALID"),
    ("MeterMap", 0): (MAX_METER_POINTS, "METER_MAP_INVALID"),
    ("KeyMap", 0): (MAX_KEY_POINTS, "KEY_MAP_INVALID"),
    ("TuningProfile", 2): (MAX_TUNING_ENTRIES, "TUNING_PROFILE_INVALID"),
    ("StepPattern", 2): (MAX_STEPS, "PATTERN_INVALID"),
    ("Step", 6): (MAX_LOCKS_PER_STEP, "STEP_INVALID"),
})


class _Reader:
    # Reader-local validated value reuse. No shared/global state or constructor bypass.
    _TIME_CACHE_LIMIT = 8192
    _PITCH_CACHE_LIMIT = 512
    _CACHE_ENTRY_CHARGE = 512
    __slots__ = ("text", "pos", "remaining", "_times", "_pitches", "_cache_charge")
    def __init__(self, text, input_bytes=0):
        self.text, self.pos = text, 0
        self.remaining = MAX_DECODE_CHARGE - input_bytes - sys.getsizeof(text)
        self._times, self._pitches = {}, {}
        self._cache_charge = 0
        if self.remaining < 0:
            raise CoreError("SERIAL_RESOURCE_BUDGET")

    def charge(self, amount):
        self.remaining -= amount
        if self.remaining < 0:
            raise CoreError("SERIAL_RESOURCE_BUDGET")
        # Never lower the original charge for any event, even a cache hit.
        # Release optional cache keys when their separate budget no longer fits.
        if self._cache_charge > self.remaining:
            self._times.clear()
            self._pitches.clear()
            self._cache_charge = 0

    def _time_value(self, n, d):
        if type(n) is not int or type(d) is not int:
            return time.MusicTime(n, d)
        key = (n, d)
        found = self._times.get(key)
        if found is not None:
            return found
        value = time.MusicTime(n, d)
        if (len(self._times) < self._TIME_CACHE_LIMIT
                and self._cache_charge + self._CACHE_ENTRY_CHARGE <= self.remaining):
            self._times[key] = value
            self._cache_charge += self._CACHE_ENTRY_CHARGE
        return value

    def _pitch_value(self, n, d):
        if type(n) is not int or type(d) is not int:
            return pitch.SoundingPitch(n, d)
        key = (n, d)
        found = self._pitches.get(key)
        if found is not None:
            return found
        value = pitch.SoundingPitch(n, d)
        if (len(self._pitches) < self._PITCH_CACHE_LIMIT
                and self._cache_charge + self._CACHE_ENTRY_CHARGE <= self.remaining):
            self._pitches[key] = value
            self._cache_charge += self._CACHE_ENTRY_CHARGE
        return value

    def string_end(self):
        # Find the closing unescaped quote before scanstring allocates a value.
        # Disjoint find ranges and disjoint backslash runs: linear in token size.
        start = self.pos + 1
        pos = start
        while True:
            end = self.text.find('"', pos)
            if end < 0:
                raise CoreError("SERIAL_SYNTAX")
            i = end - 1
            while i >= start and self.text[i] == "\\":
                i -= 1
            if (end - 1 - i) % 2 == 0:
                return end
            pos = end + 1

    def take(self, token):
        if not self.text.startswith(token, self.pos):
            raise CoreError("SERIAL_SYNTAX")
        self.pos += len(token)

    def peek(self):
        return self.text[self.pos:self.pos + 1]

    def value(self, depth=0, array_limit=None):
        require(depth <= MAX_JSON_DEPTH + 1, "SERIAL_DEPTH")
        self.charge(DECODE_VALUE_CHARGE)
        c = self.peek()
        if c == '"':
            start = self.pos
            end = self.string_end()
            self.charge(DECODE_STRING_CHAR_CHARGE * (end - start))
            try:
                v, self.pos = json.decoder.scanstring(self.text, start + 1, True)
            except (ValueError, UnicodeError):
                raise CoreError("SERIAL_SYNTAX") from None
            require(self.pos == end + 1 and unicodedata.is_normalized("NFC", v)
                    and _ESC(v) == self.text[start:self.pos], "SERIAL_NOT_CANONICAL")
            return v
        if c == "[":
            require(depth < MAX_JSON_DEPTH, "SERIAL_DEPTH")
            self.pos += 1
            vals = []
            if self.peek() != "]":
                while True:
                    if array_limit is not None and len(vals) >= array_limit[0]:
                        raise CoreError(array_limit[1])
                    vals.append(self.value(depth + 1))
                    if self.peek() != ",":
                        break
                    self.pos += 1
            self.take("]")
            return tuple(vals)
        if c == "{":
            require(depth < MAX_JSON_DEPTH, "SERIAL_DEPTH")
            if depth + 2 < MAX_JSON_DEPTH:
                m = _PLAIN.match(self.text, self.pos)
                if m is not None:
                    self.charge(DECODE_PLAIN_NOTE_CHARGE - DECODE_VALUE_CHARGE)
                    *nums, seq = m.groups()
                    a,b,x,y,d,e,v,i,r = map(int, nums)
                    result = events.MusicEvent(self._time_value(a,b),
                        events.NoteEvent(self._pitch_value(x,y),self._time_value(d,e),v,None,i,None,r),
                        None if seq == "null" else int(seq))
                    self.pos = m.end()
                    return result
            # Extra charge for the object itself, its positional field list
            # and constructor state, separate from its recursively read fields.
            self.charge(DECODE_VALUE_CHARGE)
            self.take('{"@":"')
            m = _TAG.match(self.text, self.pos)
            require(m is not None, "SERIAL_SHAPE")
            tag = m.group()
            self.pos = m.end()
            self.take('","f":[')
            cls = TYPES.get(tag)
            require(cls is not None or tag == REGISTRY_TAG, "SERIAL_TYPE_REFUSED")
            count = 1 if tag == REGISTRY_TAG else len(_FIELDS[cls])
            vals = []
            for i in range(count):
                if i:
                    self.take(",")
                vals.append(self.value(depth + 1, _ARRAY_LIMITS.get((tag, i))))
            self.take("]}")
            try:
                if tag == REGISTRY_TAG:
                    require(type(vals[0]) is tuple, "SERIAL_SHAPE")
                    return registry.Registry(vals[0])
                return cls(*vals)
            except CoreError:
                raise
            except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
                raise CoreError("SERIAL_CONSTRUCT") from None
        for token, value in (("null",None),("true",True),("false",False)):
            if self.text.startswith(token, self.pos):
                self.pos += len(token)
                return value
        m = _NUMBER.match(self.text, self.pos)
        require(m is not None, "SERIAL_SYNTAX")
        v = int(m.group())
        require(-_INT_LIMIT < v < _INT_LIMIT, "SERIAL_INT_RANGE")
        self.pos = m.end()
        return v


def _preflight_bytes(data):
    require(type(data) is bytes and 1 <= len(data) <= MAX_SERIALIZED_BYTES, "SERIAL_SIZE")
    # Preflight the worst retained Unicode representation before decoding.
    # ASCII/Latin-1 can use one byte per codepoint, BMP two, astral four.
    width = 1
    if not data.isascii():
        if re.search(rb"[\xf0-\xf4]", data):
            width = 4
        elif re.search(rb"[\xc4-\xef]", data):
            width = 2
    require(len(data) * (1 + width) + 128 <= MAX_DECODE_CHARGE,
            "SERIAL_RESOURCE_BUDGET")


def loads(data):
    """Bounded canonical decoder; contract constructors are never bypassed."""
    _preflight_bytes(data)
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise CoreError("SERIAL_ENCODING") from None
    return _load_canonical_text(text, len(data))


def loads_text(text, *, expected_digest=None, _with_depth=False):
    """Decode existing Unicode text without retaining a duplicate decoded string.

    The UTF-8 bytes are derived only from this exact str. If a digest is
    provided it must match those bytes before decoding any contract objects.
    All original byte-size, resource, constructor and canonical checks remain.
    """
    require(type(text) is str and 1 <= len(text) <= MAX_SERIALIZED_BYTES, "SERIAL_SIZE")
    # ASCII has a known exact UTF-8 byte length and representation width.
    # Preserve the same preflight arithmetic and strict canonical decoder.
    if text.isascii():
        size = len(text)
        require(size * 2 + 128 <= MAX_DECODE_CHARGE, "SERIAL_RESOURCE_BUDGET")
        if expected_digest is not None:
            require(type(expected_digest) is str, "SERIAL_DIGEST_MISMATCH")
            h = hashlib.sha256()
            for offset in range(0, size, 65536):
                h.update(text[offset:offset + 65536].encode("ascii"))
            require(h.hexdigest() == expected_digest, "SERIAL_DIGEST_MISMATCH")
        return _load_canonical_text(text, size, _with_depth=_with_depth)
    try:
        raw = text.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        raise CoreError("SERIAL_ENCODING") from None
    _preflight_bytes(raw)
    if expected_digest is not None:
        require(type(expected_digest) is str and hashlib.sha256(raw).hexdigest() == expected_digest,
                "SERIAL_DIGEST_MISMATCH")
    size = len(raw)
    del raw
    return _load_canonical_text(text, size, _with_depth=_with_depth)


def _load_canonical_text(text, input_bytes, *, _with_depth=False):
    r = _Reader(text, input_bytes)
    r.take('{"format":"%s","root":' % FORMAT)
    obj = r.value()
    r.take(',"version":%d}' % FORMAT_VERSION)
    require(r.pos == len(text), "SERIAL_NOT_CANONICAL")
    # Reader-local cache keys no longer serve any purpose after construction.
    del r
    # Verify normalized constructors and exact canonical representation.
    out = _CompareOutput(text)
    out.append('{"format":"%s","root":' % FORMAT)
    _emit(obj, 0, out)
    out.append(',"version":%d}' % FORMAT_VERSION)
    require(out.pos == len(text), "SERIAL_NOT_CANONICAL")
    return (obj, out.max_depth) if _with_depth else obj


def digest(obj):
    h = hashlib.sha256()
    update_digest(h, obj)
    return h.hexdigest()


assert all(is_dataclass(t) for t in _TYPES)
