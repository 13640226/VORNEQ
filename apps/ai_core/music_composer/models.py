"""Immutable score model and bounded semantic validation (C01 only)."""
from dataclasses import dataclass
from .errors import ComposerError
from .scales import key_info

PPQ=480
MAX_BARS=256
METERS=((3,4),(4,4),(6,8))
MAX_TRACKS=16
MAX_NOTES=100000
MAX_BYTES=4*1024*1024
STYLES=("classical","pop","ambient","jazz")
VERSION="music-c01-v1"

@dataclass(frozen=True)
class Key:
    name: str

@dataclass(frozen=True)
class TimeSignature:
    numerator: int=4
    denominator: int=4

    @property
    def bar_ticks(self):
        return self.numerator*4*PPQ//self.denominator

    @property
    def beat_ticks(self):
        """The felt beat: a dotted quarter in 6/8, otherwise a quarter."""
        return 3*PPQ//2 if (self.numerator,self.denominator)==(6,8) else PPQ

@dataclass(frozen=True)
class TempoEvent:
    tick: int
    bpm: int

@dataclass(frozen=True)
class Note:
    pitch: int
    velocity: int
    start_tick: int
    dur_tick: int
    cents: int=0

@dataclass(frozen=True)
class Track:
    name: str
    channel: int
    program: int
    notes: tuple
    percussion: bool=False

@dataclass(frozen=True)
class Chord:
    bar: int
    degree: int
    pitch_classes: tuple

@dataclass(frozen=True)
class Section:
    name: str
    start_bar: int
    bars: int

@dataclass(frozen=True)
class ComposeSpec:
    key: str="C major"
    style: str="classical"
    tempo_bpm: int=100
    bars: int=32
    seed: int=0
    meter: int=4

@dataclass(frozen=True)
class Score:
    key: Key
    meter: TimeSignature
    bars: int
    tempos: tuple
    tracks: tuple
    chords: tuple
    sections: tuple
    seed: int
    style: str
    version: str=VERSION
    ppq: int=PPQ

    @property
    def end_tick(self):
        return self.bars*self.meter.bar_ticks

def integer(value, low, high, field):
    if type(value) is not int or not low<=value<=high:
        raise ComposerError("invalid "+field)
    return value

def name_ok(value):
    return type(value) is str and 0<len(value)<=40 and value.isascii() and all(32<=ord(c)<=126 for c in value) and value==value.strip()

def validate_spec(spec):
    if type(spec) is not ComposeSpec:
        raise ComposerError("typed composition spec required")
    key_info(spec.key)
    if type(spec.style) is not str or spec.style not in STYLES:
        raise ComposerError("unsupported style")
    integer(spec.tempo_bpm,20,400,"tempo")
    integer(spec.bars,1,MAX_BARS,"bars")
    integer(spec.seed,0,2**31-1,"seed")
    integer(spec.meter,3,4,"meter")
    # Conservative upper estimate for the five fixed generated tracks.
    if spec.bars*64>MAX_NOTES:
        raise ComposerError("estimated note budget exceeded")
    return spec

def note_key(n):
    return (n.start_tick,n.pitch,n.dur_tick,n.velocity,n.cents)

def validate_score(score, *, for_midi=False):
    if type(score) is not Score or type(for_midi) is not bool:
        raise ComposerError("typed score required")
    if type(score.key) is not Key or type(score.meter) is not TimeSignature:
        raise ComposerError("invalid key or meter")
    _,_,_,scale=key_info(score.key.name)
    if (type(score.meter.numerator) is not int or type(score.meter.denominator) is not int
            or (score.meter.numerator,score.meter.denominator) not in METERS):
        raise ComposerError("invalid meter")
    validate_spec(ComposeSpec(score.key.name,score.style,100,score.bars,score.seed))
    if type(score.ppq) is not int or score.ppq!=PPQ or type(score.version) is not str or score.version!=VERSION:
        raise ComposerError("unsupported score version")
    end=score.end_tick
    if type(score.tempos) is not tuple or not 1<=len(score.tempos)<=MAX_BARS:
        raise ComposerError("invalid tempo map")
    last=-1
    for t in score.tempos:
        if type(t) is not TempoEvent:
            raise ComposerError("invalid tempo event")
        integer(t.tick,0,end-1,"tempo tick")
        integer(t.bpm,20,400,"tempo bpm")
        if t.tick<=last or (last==-1 and t.tick!=0):
            raise ComposerError("tempo map must start at zero and increase")
        last=t.tick
    if type(score.sections) is not tuple or not 1<=len(score.sections)<=score.bars:
        raise ComposerError("invalid sections")
    pos=0
    for sec in score.sections:
        if type(sec) is not Section or not name_ok(sec.name):
            raise ComposerError("invalid section")
        integer(sec.start_bar,0,score.bars-1,"section start")
        integer(sec.bars,1,score.bars,"section bars")
        if sec.start_bar!=pos:
            raise ComposerError("section gap or overlap")
        pos+=sec.bars
    if pos!=score.bars:
        raise ComposerError("section coverage")
    if type(score.chords) is not tuple or len(score.chords)!=score.bars:
        raise ComposerError("one chord per bar required")
    for bar,ch in enumerate(score.chords):
        if type(ch) is not Chord:
            raise ComposerError("invalid chord")
        integer(ch.bar,bar,bar,"chord bar")
        integer(ch.degree,0,6,"chord degree")
        if type(ch.pitch_classes) is not tuple or len(ch.pitch_classes) not in (3,4):
            raise ComposerError("invalid chord tones")
        for pc in ch.pitch_classes:
            integer(pc,0,11,"pitch class")
        expected=tuple(scale[(ch.degree+2*i)%7] for i in range(len(ch.pitch_classes)))
        if ch.pitch_classes!=expected:
            raise ComposerError("non-diatonic chord")
    if type(score.tracks) is not tuple or not 1<=len(score.tracks)<=MAX_TRACKS:
        raise ComposerError("invalid track count")
    names=set()
    channels=set()
    count=0
    for track in score.tracks:
        if type(track) is not Track or not name_ok(track.name) or track.name=="Conductor" or track.name in names:
            raise ComposerError("invalid or duplicate track name")
        names.add(track.name)
        integer(track.channel,0,15,"channel")
        integer(track.program,0,127,"program")
        if track.channel in channels or type(track.percussion) is not bool or track.percussion!=(track.channel==9):
            raise ComposerError("channel collision or percussion mismatch")
        if track.percussion and track.program!=0:
            raise ComposerError("unsupported percussion program")
        channels.add(track.channel)
        if type(track.notes) is not tuple or not track.notes:
            raise ComposerError("invalid note list")
        count+=len(track.notes)
        if count>MAX_NOTES:
            raise ComposerError("note budget exceeded")
        prev=None
        ends={}
        for n in track.notes:
            if type(n) is not Note:
                raise ComposerError("invalid note")
            integer(n.pitch,0,127,"pitch")
            integer(n.velocity,1,127,"velocity")
            integer(n.start_tick,0,end-1,"note start")
            integer(n.dur_tick,1,end-n.start_tick,"duration")
            integer(n.cents,-99,99,"cents")
            if for_midi and n.cents:
                raise ComposerError("microtonal MIDI export not enabled")
            k=note_key(n)
            if prev is not None and k<prev:
                raise ComposerError("noncanonical note ordering")
            prev=k
            if ends.get(n.pitch,-1)>n.start_tick:
                raise ComposerError("same channel/pitch overlap")
            ends[n.pitch]=n.start_tick+n.dur_tick
    return score
