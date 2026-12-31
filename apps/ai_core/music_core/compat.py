"""Lossless bridges to MUSIC-C01 and MUSIC-C02B. Read-only use of their APIs;
no existing file is modified.

C01 Score  <->  V2 Score     exact round trip (to_c01(from_c01(s)) == s), so the
                             C01 MIDI writer reproduces its golden bytes.
C02B receipt  -> IntakeSummary  structure counts only; never content, never an
                             admission (publication stays False, LAB only).
"""
from .immutable import ContractMeta, sealed_dataclass
from fractions import Fraction

from apps.ai_core.music_composer import models as c01
from apps.ai_core.music_composer.intake_types import LabReceipt, Structure

from .errors import CoreError, integer, require
from .events import MusicEvent, NoteEvent
from .ownership import Provenance, SYNTHETIC_OWNER
from .pitch import SoundingPitch
from .score import ArrangementSection, ChordSymbol, InstrumentAssignment, Score, Track
from .time import KeyMap, KeyPoint, MeterMap, MeterPoint, MusicTime, TempoMap, TempoPoint

C01_PPQ = c01.PPQ
_ROLE = {"Melody": "vorneq:role:melody", "Harmony": "vorneq:role:harmony", "Bass": "vorneq:role:bass",
         "Arpeggio": "vorneq:role:arp", "Drums": "vorneq:role:drums"}


def _t(ticks):
    return MusicTime.from_ticks(ticks, C01_PPQ)


def _section_slug(i):
    return "s%03d" % i


def from_c01(score, provenance=None):
    """Convert a validated C01 Score into a V2 Score (AUTHORED, C01 provenance)."""
    require(type(score) is c01.Score, "C01_INVALID")
    try:
        c01.validate_score(score)
    except c01.ComposerError:
        raise CoreError("C01_INVALID") from None
    prov = provenance or Provenance("C01_COMPOSER", SYNTHETIC_OWNER, score.version)
    bar = score.meter.bar_ticks
    tracks = []
    for i, tr in enumerate(score.tracks):
        evs = []
        for n in tr.notes:
            require(-50 <= n.cents <= 49, "C01_AMBIGUOUS_CENTS")
            evs.append(MusicEvent(_t(n.start_tick), NoteEvent(SoundingPitch.from_midi(n.pitch, n.cents),
                                                               _t(n.dur_tick), n.velocity)))
        evs.sort(key=MusicEvent.sort_key)
        tracks.append(Track("t%02d" % i, tr.name, _ROLE.get(tr.name, "vorneq:role:generic"), "AUTHORED",
                            InstrumentAssignment(tr.channel, tr.program, percussion=tr.percussion),
                            tuple(evs)))
    sections = tuple(ArrangementSection(_section_slug(i), "vorneq:section:part", _t(s.start_bar * bar),
                                        _t(s.bars * bar), s.name)
                     for i, s in enumerate(score.sections))
    harmony = tuple(ChordSymbol(_t(c.bar * bar), _t(bar), c.pitch_classes, c.degree) for c in score.chords)
    meta = (("c01.bars", str(score.bars)), ("c01.ppq", str(score.ppq)), ("c01.seed", str(score.seed)),
            ("c01.style", score.style), ("c01.version", score.version))
    return Score(
        title="C01 " + score.style + " " + score.key.name,
        provenance=prov,
        length=_t(score.end_tick),
        tempo_map=TempoMap(tuple(TempoPoint(_t(t.tick), t.bpm * 1000) for t in score.tempos)),
        meter_map=MeterMap((MeterPoint(_t(0), score.meter.numerator, score.meter.denominator),)),
        key_map=KeyMap((KeyPoint(_t(0), score.key.name),)),
        tracks=tuple(tracks),
        sections=sections,
        harmony=harmony,
        metadata=meta,
    )


def _ticks(t):
    return t.to_ticks(C01_PPQ)


def to_c01(score):
    """Reconstruct the exact C01 Score. Refuses anything C01 cannot represent."""
    require(type(score) is Score, "C01_UNREPRESENTABLE")
    meta = dict(score.metadata)
    for k in ("c01.bars", "c01.ppq", "c01.seed", "c01.style", "c01.version"):
        require(k in meta, "C01_UNREPRESENTABLE")
    try:
        bars, ppq, seed = int(meta["c01.bars"]), int(meta["c01.ppq"]), int(meta["c01.seed"])
    except ValueError:
        raise CoreError("C01_UNREPRESENTABLE") from None
    require(ppq == C01_PPQ and len(score.meter_map.points) == 1 and len(score.key_map.points) == 1,
            "C01_UNREPRESENTABLE")
    mp = score.meter_map.points[0]
    bar = c01.TimeSignature(mp.numerator, mp.denominator).bar_ticks
    tracks = []
    for tr in score.tracks:
        require(tr.source_of_truth == "AUTHORED" and not tr.automation, "C01_UNREPRESENTABLE")
        ia = tr.instrument
        require(ia.channel is not None and ia.program is not None and ia.bank_msb is None and ia.bank_lsb is None and ia.voice_id is None,
                "C01_UNREPRESENTABLE")
        notes = []
        for e in tr.events:
            p = e.payload
            require(type(p) is NoteEvent and p.notated is None and p.voice_index == 0 and p.release_velocity == 0
                    and p.articulation_id is None, "C01_UNREPRESENTABLE")
            require(e.source_sequence is None and p.sounding.denominator == 1, "C01_UNREPRESENTABLE")
            midi, residual = p.sounding.nearest_midi()
            cents, sub = divmod(residual, 100)
            require(sub == 0 and -50 <= cents <= 49, "C01_UNREPRESENTABLE")
            notes.append(c01.Note(midi, p.velocity, _ticks(e.at), _ticks(p.duration), cents))
        notes.sort(key=c01.note_key)
        tracks.append(c01.Track(tr.name, ia.channel, ia.program, tuple(notes), ia.percussion))
    sections = []
    for s in score.sections:
        start, length = _ticks(s.start), _ticks(s.length)
        require(start % bar == 0 and length % bar == 0, "C01_UNREPRESENTABLE")
        sections.append(c01.Section(s.label, start // bar, length // bar))
    chords = []
    for ch in score.harmony:
        at = _ticks(ch.at)
        require(at % bar == 0 and ch.degree is not None, "C01_UNREPRESENTABLE")
        chords.append(c01.Chord(at // bar, ch.degree, ch.pitch_classes))
    tempos = []
    for tp in score.tempo_map.points:
        require(tp.bpm_milli % 1000 == 0, "C01_UNREPRESENTABLE")
        tempos.append(c01.TempoEvent(_ticks(tp.at), tp.bpm_milli // 1000))
    out = c01.Score(c01.Key(score.key_map.points[0].label), c01.TimeSignature(mp.numerator, mp.denominator),
                    bars, tuple(tempos), tuple(tracks), tuple(chords), tuple(sections), seed,
                    meta["c01.style"], meta["c01.version"], ppq)
    try:
        c01.validate_score(out)
    except c01.ComposerError:
        raise CoreError("C01_UNREPRESENTABLE") from None
    # Prove the projection is lossless, including new fields unknown to C01.
    require(from_c01(out, provenance=score.provenance) == score, "C01_UNREPRESENTABLE")
    return out


@sealed_dataclass
class IntakeSummary(metaclass=ContractMeta):
    """What V2 may learn from a C02B LAB receipt: format and bounded counts.
    It holds no musical content and grants nothing."""
    status: str
    reason: str
    format: object
    tracks_or_parts: int
    notes: int
    end: object
    sha256: object
    publication_allowed: bool = False

    def __post_init__(self):
        require(self.publication_allowed is False, "INTAKE_SUMMARY_PUBLICATION")
        require(type(self.status) is str and type(self.reason) is str, "INTAKE_SUMMARY_INVALID")
        require(self.format is None or type(self.format) is str, "INTAKE_SUMMARY_INVALID")
        integer(self.tracks_or_parts, 0, 17, "INTAKE_SUMMARY_INVALID")
        integer(self.notes, 0, 100000, "INTAKE_SUMMARY_INVALID")
        require(self.end is None or type(self.end) is MusicTime, "INTAKE_SUMMARY_INVALID")
        require(self.sha256 is None or (type(self.sha256) is str and len(self.sha256) == 64
                and all(ch in "0123456789abcdef" for ch in self.sha256)), "INTAKE_SUMMARY_INVALID")


def from_c02b_receipt(receipt):
    require(type(receipt) is LabReceipt, "C02B_INVALID")
    require(receipt.publication_allowed is False, "C02B_PUBLICATION_FLAG")
    s = receipt.structure
    if receipt.status != "LAB_VALIDATED" or s is None:
        return IntakeSummary(receipt.status, receipt.reason, None, 0, 0, None, receipt.sha256)
    require(type(s) is Structure, "C02B_INVALID")
    integer(s.division, 1, 960, "C02B_INVALID")
    end = MusicTime.from_fraction(Fraction(s.end_tick, s.division), _extended())
    return IntakeSummary(receipt.status, receipt.reason, s.format, s.tracks_or_parts, s.notes, end, receipt.sha256)


def _extended():
    from .time import EXTENDED_POLICY
    return EXTENDED_POLICY
