"""MusicXML 4.0 (score-partwise) writer with independent round-trip verification.

Uses the C01 validator shared with MIDI (no microtonal cents), plus
MusicXML-specific voice and byte bounds. This is a notation/performance
projection, not the lossless V2 interchange format.

Mapping
* divisions = PPQ (480): a duration in ticks IS the MusicXML duration.
* Notes crossing a barline are split and tied (<tie>/<tied>).
* Overlapping notes in one track become voices (<backup> between voices);
  notes with identical start and duration in one voice become <chord/>.
* Velocity is kept in the standard ``dynamics`` note attribute (percent of 90).
* Percussion: one <score-instrument> per MIDI key, notes are <unpitched> and
  reference it, so the exact drum key survives.
* Tempo map: <direction><sound tempo/> (with <offset> inside a measure);
  sections: rehearsal marks.

Bytes are returned only after ``validate_musicxml`` rebuilt every note
(pitch, velocity, start, duration) from the XML and matched the score exactly.
No DOCTYPE, no entities, no dates: the output is deterministic.
"""
from decimal import Decimal
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

from .errors import ComposerError
from .models import METERS, PPQ, TimeSignature, validate_score
from .scales import key_info

MAX_XML_BYTES = 16 * 1024 * 1024
MAX_VOICES = 16
_SHARP = ("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0), ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0)
_FLAT = ("C", 0), ("D", -1), ("D", 0), ("E", -1), ("E", 0), ("F", 0), ("G", -1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0)
_STEP_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_TYPES = ((1920, "whole"), (960, "half"), (480, "quarter"), (240, "eighth"), (120, "16th"), (60, "32nd"), (30, "64th"))


class MusicXMLError(ComposerError):
    pass


def _type_and_dots(duration):
    for base, name in _TYPES:
        for dots, factor in ((0, Decimal(1)), (1, Decimal("1.5")), (2, Decimal("1.75"))):
            if Decimal(base) * factor == duration:
                return name, dots
    return None, 0


def _dynamics(velocity):
    return format((Decimal(velocity) * 100 / 90).quantize(Decimal("0.000001")), "f")


def _velocity(dynamics):
    return int((Decimal(dynamics) * 90 / 100).to_integral_value())


def _split(notes, measure_len):
    """Split notes at barlines -> {measure: [(start, dur, pitch, vel, tie_start, tie_stop)]}."""
    out = {}
    for n in notes:
        start, end = n.start_tick, n.start_tick + n.dur_tick
        while start < end:
            m = start // measure_len
            seg_end = min(end, (m + 1) * measure_len)
            out.setdefault(m, []).append(
                (start, seg_end - start, n.pitch, n.velocity, seg_end < end, start > n.start_tick))
            start = seg_end
    return out


def _voices(segments):
    groups = {}
    for seg in segments:
        groups.setdefault((seg[0], seg[1]), []).append(seg)
    voices = []                                   # [[end, [groups]]]
    for key in sorted(groups):
        group = sorted(groups[key], key=lambda s: s[2])
        for voice in voices:
            if voice[0] <= key[0]:
                voice[0] = key[0] + key[1]
                voice[1].append(group)
                break
        else:
            voices.append([key[0] + key[1], [group]])
    if len(voices) > MAX_VOICES:
        raise MusicXMLError("too many simultaneous voices")
    return [v[1] for v in voices]


def _note_xml(seg, voice, chord, percussion, part_id, spelling):
    start, dur, pitch, vel, tie_start, tie_stop = seg
    x = [f'<note dynamics="{_dynamics(vel)}">']
    if chord:
        x.append("<chord/>")
    step, alter = spelling[pitch % 12]
    octave = pitch // 12 - 1
    if percussion:
        x.append(f"<unpitched><display-step>{step}</display-step><display-octave>{octave}</display-octave></unpitched>")
    else:
        x.append(f"<pitch><step>{step}</step>" + (f"<alter>{alter}</alter>" if alter else "")
                 + f"<octave>{octave}</octave></pitch>")
    x.append(f"<duration>{dur}</duration>")
    if tie_stop:
        x.append('<tie type="stop"/>')
    if tie_start:
        x.append('<tie type="start"/>')
    if percussion:
        x.append(f'<instrument id="{part_id}-X{pitch}"/>')
    x.append(f"<voice>{voice}</voice>")
    kind, dots = _type_and_dots(Decimal(dur))
    if kind:
        x.append(f"<type>{kind}</type>" + "<dot/>" * dots)
    if tie_start or tie_stop:
        x.append("<notations>" + ('<tied type="stop"/>' if tie_stop else "")
                 + ('<tied type="start"/>' if tie_start else "") + "</notations>")
    x.append("</note>")
    return "".join(x)


def _rest_xml(dur, voice, whole_measure=False):
    return (f'<note><rest{" measure=" + quoteattr("yes") if whole_measure else ""}/>'
            f"<duration>{dur}</duration><voice>{voice}</voice></note>")


def export_musicxml(score, *, title=None):
    validate_score(score, for_midi=True)
    if title is not None and (type(title) is not str or not 0 < len(title) <= 120):
        raise MusicXMLError("invalid title")
    _, minor, fifths, _ = key_info(score.key.name)
    spelling = _FLAT if fifths < 0 else _SHARP
    measure_len = score.meter.bar_ticks
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<score-partwise version="4.0">']
    if title:
        out.append(f"<work><work-title>{escape(title)}</work-title></work>")
    out.append("<identification><encoding><software>VORNEQ music-studio-01</software>"
               "</encoding></identification><part-list>")
    for i, tr in enumerate(score.tracks, 1):
        pid = f"P{i}"
        out.append(f'<score-part id="{pid}"><part-name>{escape(tr.name)}</part-name>')
        if tr.percussion:
            keys = sorted({n.pitch for n in tr.notes})
            out.extend(f'<score-instrument id="{pid}-X{k}"><instrument-name>Key {k}</instrument-name></score-instrument>'
                       for k in keys)
            out.extend(f'<midi-instrument id="{pid}-X{k}"><midi-channel>{tr.channel + 1}</midi-channel>'
                       f"<midi-unpitched>{k + 1}</midi-unpitched></midi-instrument>" for k in keys)
        else:
            out.append(f'<score-instrument id="{pid}-I1"><instrument-name>{escape(tr.name)}</instrument-name>'
                       f'</score-instrument><midi-instrument id="{pid}-I1"><midi-channel>{tr.channel + 1}'
                       f"</midi-channel><midi-program>{tr.program + 1}</midi-program></midi-instrument>")
        out.append("</score-part>")
    out.append("</part-list>")
    tempos = {}
    for t in score.tempos:
        tempos.setdefault(t.tick // measure_len, []).append(t)
    sections = {s.start_bar: s.name for s in score.sections}
    for i, tr in enumerate(score.tracks, 1):
        pid = f"P{i}"
        by_measure = _split(tr.notes, measure_len)
        low = sum(n.pitch for n in tr.notes) / len(tr.notes) < 60
        out.append(f'<part id="{pid}">')
        for m in range(score.bars):
            out.append(f'<measure number="{m + 1}">')
            if m == 0:
                clef = ("<sign>percussion</sign>" if tr.percussion
                        else "<sign>F</sign><line>4</line>" if low else "<sign>G</sign><line>2</line>")
                out.append(f"<attributes><divisions>{PPQ}</divisions><key><fifths>{fifths}</fifths>"
                           f"<mode>{'minor' if minor else 'major'}</mode></key><time><beats>"
                           f"{score.meter.numerator}</beats><beat-type>{score.meter.denominator}</beat-type></time>"
                           f"<clef>{clef}</clef></attributes>")
            if i == 1:
                if m in sections:
                    out.append(f'<direction placement="above"><direction-type><rehearsal>{escape(sections[m])}'
                               f"</rehearsal></direction-type></direction>")
                for t in tempos.get(m, ()):
                    offset = t.tick - m * measure_len
                    beat, dot = t.bpm, ""
                    if score.meter.beat_ticks != PPQ and t.bpm * 2 % 3 == 0:
                        beat, dot = t.bpm * 2 // 3, "<beat-unit-dot/>"  # sound tempo below stays per quarter
                    out.append('<direction placement="above"><direction-type><metronome><beat-unit>quarter'
                               f"</beat-unit>{dot}<per-minute>{beat}</per-minute></metronome></direction-type>"
                               + (f"<offset>{offset}</offset>" if offset else "")
                               + f'<sound tempo="{t.bpm}"/></direction>')
            voices = _voices(by_measure.get(m, []))
            if not voices:
                out.append(_rest_xml(measure_len, 1, whole_measure=True))
            for v, groups in enumerate(voices, 1):
                if v > 1:
                    out.append(f"<backup><duration>{measure_len}</duration></backup>")
                cursor = m * measure_len
                for group in groups:
                    start, dur = group[0][0], group[0][1]
                    if start > cursor:
                        out.append(_rest_xml(start - cursor, v))
                    for k, seg in enumerate(group):
                        out.append(_note_xml(seg, v, k > 0, tr.percussion, pid, spelling))
                    cursor = start + dur
                if cursor < (m + 1) * measure_len:
                    out.append(_rest_xml((m + 1) * measure_len - cursor, v))
            out.append("</measure>")
        out.append("</part>")
    out.append("</score-partwise>")
    data = "".join(out).encode("utf-8")
    if len(data) > MAX_XML_BYTES:
        raise MusicXMLError("MusicXML byte budget exceeded")
    validate_musicxml(data, score)
    return data


def _int(el, path):
    node = el.find(path)
    if node is None or node.text is None or not node.text.lstrip("-").isdigit():
        raise MusicXMLError("MUSICXML_FIELD " + path)
    return int(node.text)


def _generated_root(data):
    """Only our bounded UTF-8 generated format, never arbitrary XML intake."""
    if type(data) is not bytes or not 0 < len(data) <= MAX_XML_BYTES:
        raise MusicXMLError("MUSICXML_SIZE")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise MusicXMLError("MUSICXML_DECLARATION")
    if not data.startswith(b'<?xml version="1.0" encoding="UTF-8"?>') or b"\x00" in data:
        raise MusicXMLError("MUSICXML_ENCODING")
    try:
        return ET.fromstring(data.decode("utf-8", errors="strict"))
    except (UnicodeError, ET.ParseError):
        raise MusicXMLError("MUSICXML_PARSE") from None


def parse_notes(data):
    """Rebuild note facts from our generated MusicXML; not an intake API."""
    return _parse_notes_root(_generated_root(data))


def _parse_notes_root(root):
    if root.tag != "score-partwise" or root.get("version") != "4.0":
        raise MusicXMLError("MUSICXML_ROOT")
    listed = [sp.get("id") for sp in root.findall("part-list/score-part")]
    parts = root.findall("part")
    if listed != [p.get("id") for p in parts] or not parts or len(set(listed)) != len(listed):
        raise MusicXMLError("MUSICXML_PART_LIST")
    result, header = {}, None
    for part in parts:
        pid = part.get("id")
        notes, open_ties, measure_len, pos = [], {}, None, 0
        for number, measure in enumerate(part.findall("measure"), 1):
            if measure.get("number") != str(number):
                raise MusicXMLError("MUSICXML_MEASURE_NUMBER")
            attrs = measure.find("attributes")
            if attrs is not None:
                if _int(attrs, "divisions") != PPQ:
                    raise MusicXMLError("MUSICXML_DIVISIONS")
                meter = (_int(attrs, "time/beats"), _int(attrs, "time/beat-type"))
                if meter not in METERS:
                    raise MusicXMLError("MUSICXML_METER")
                measure_len = TimeSignature(*meter).bar_ticks
                facts = (_int(attrs, "key/fifths"), *meter)
                if header is None:
                    header = facts
                elif header != facts:
                    raise MusicXMLError("MUSICXML_HEADER_MISMATCH")
            if measure_len is None:
                raise MusicXMLError("MUSICXML_ATTRIBUTES")
            start_of_measure, cursor, last_start, voice_end = pos, pos, pos, set()
            for el in measure:
                if el.tag == "backup":
                    voice_end.add(cursor)
                    cursor -= _int(el, "duration")
                    if cursor != start_of_measure:
                        raise MusicXMLError("MUSICXML_BACKUP")
                elif el.tag == "note":
                    dur = _int(el, "duration")
                    if dur <= 0:
                        raise MusicXMLError("MUSICXML_DURATION")
                    chord = el.find("chord") is not None
                    start = last_start if chord else cursor
                    if not chord:
                        last_start, cursor = cursor, cursor + dur
                    if el.find("rest") is not None:
                        continue
                    inst = el.find("instrument")
                    if inst is not None:
                        pitch = int(inst.get("id").rsplit("-X", 1)[1])
                    else:
                        p = el.find("pitch")
                        if p is None:
                            raise MusicXMLError("MUSICXML_PITCH")
                        step = p.findtext("step")
                        if step not in _STEP_PC:
                            raise MusicXMLError("MUSICXML_PITCH")
                        alter = int(p.findtext("alter") or 0)
                        pitch = (_int(p, "octave") + 1) * 12 + _STEP_PC[step] + alter
                    velocity = _velocity(el.get("dynamics"))
                    ties = {t.get("type") for t in el.findall("tie")}
                    key = (pitch, velocity)
                    if "stop" in ties:
                        prev = open_ties.pop(key, None)
                        if prev is None or prev[0] + prev[2] != start:
                            raise MusicXMLError("MUSICXML_TIE")
                        prev[2] += dur
                        entry = prev
                    else:
                        entry = [start, pitch, dur, velocity]
                        notes.append(entry)
                    if "start" in ties:
                        open_ties[key] = entry
            voice_end.add(cursor)
            if voice_end != {start_of_measure + measure_len}:
                raise MusicXMLError("MUSICXML_MEASURE_LENGTH")
            pos = start_of_measure + measure_len
        if open_ties:
            raise MusicXMLError("MUSICXML_TIE")
        result[pid] = sorted(tuple(n) for n in notes)
    return result, header


def _shown_quarters(direction, meter):
    """What the printed metronome mark means in quarters per minute."""
    text = direction.findtext("direction-type/metronome/per-minute") or ""
    if not text.isascii() or not text.isdigit() or len(text) > 4:
        return None
    dots = len(direction.findall("direction-type/metronome/beat-unit-dot"))
    if dots and (dots != 1 or meter.beat_ticks == PPQ):
        return None
    return Decimal(text) * (Decimal("1.5") if dots else 1)


def validate_musicxml(data, score):
    """Round-trip proof: the XML must encode exactly the score's notes."""
    validate_score(score, for_midi=True)
    root = _generated_root(data)
    parsed, header = _parse_notes_root(root)
    _, minor, fifths, _ = key_info(score.key.name)
    if header != (fifths, score.meter.numerator, score.meter.denominator) or len(parsed) != len(score.tracks):
        raise MusicXMLError("MUSICXML_HEADER_MISMATCH")
    sections = [(s.start_bar, s.name) for s in score.sections]
    tempos = [(t.tick, t.bpm) for t in score.tempos]
    measure_len = score.meter.bar_ticks
    for i, (tr, part, definition) in enumerate(zip(
            score.tracks, root.findall("part"), root.findall("part-list/score-part")), 1):
        pid = f"P{i}"
        expected = sorted((n.start_tick, n.pitch, n.dur_tick, n.velocity) for n in tr.notes)
        if parsed.get(pid) != expected or part.get("id") != pid:
            raise MusicXMLError("MUSICXML_ROUNDTRIP_MISMATCH")
        if definition.findtext("part-name") != tr.name:
            raise MusicXMLError("MUSICXML_INSTRUMENT_MISMATCH")
        instruments = definition.findall("midi-instrument")
        expected_instruments = (
            [(f"{pid}-X{k}", str(tr.channel + 1), None, str(k + 1))
             for k in sorted({n.pitch for n in tr.notes})]
            if tr.percussion else [(f"{pid}-I1", str(tr.channel + 1), str(tr.program + 1), None)])
        actual_instruments = [(el.get("id"), el.findtext("midi-channel"),
                               el.findtext("midi-program"), el.findtext("midi-unpitched"))
                              for el in instruments]
        if actual_instruments != expected_instruments:
            raise MusicXMLError("MUSICXML_INSTRUMENT_MISMATCH")
        measures = part.findall("measure")
        if len(measures) != score.bars:
            raise MusicXMLError("MUSICXML_MEASURE_COUNT")
        actual_sections, actual_tempos = [], []
        for m, measure in enumerate(measures):
            attrs = measure.find("attributes")
            if m == 0:
                if attrs is None or attrs.findtext("key/mode") != ("minor" if minor else "major"):
                    raise MusicXMLError("MUSICXML_KEY_MODE")
            elif attrs is not None:
                raise MusicXMLError("MUSICXML_UNEXPECTED_ATTRIBUTES")
            for direction in measure.findall("direction"):
                label = direction.findtext("direction-type/rehearsal")
                sound = direction.find("sound")
                if label is not None:
                    actual_sections.append((m, label))
                elif sound is not None:
                    offset = direction.findtext("offset") or "0"
                    bpm = sound.get("tempo")
                    if (not offset.isascii() or not offset.isdigit() or len(offset) > 10 or
                            bpm is None or not bpm.isascii() or not bpm.isdigit() or len(bpm) > 4 or
                            direction.findtext("direction-type/metronome/beat-unit") != "quarter" or
                            _shown_quarters(direction, score.meter) != Decimal(bpm) or
                            not 0 <= int(offset) < measure_len):
                        raise MusicXMLError("MUSICXML_TEMPO")
                    actual_tempos.append((m * measure_len + int(offset), int(bpm)))
                else:
                    raise MusicXMLError("MUSICXML_DIRECTION")
        if actual_sections != (sections if i == 1 else []) or actual_tempos != (tempos if i == 1 else []):
            raise MusicXMLError("MUSICXML_TIMELINE_MISMATCH")
    return True
