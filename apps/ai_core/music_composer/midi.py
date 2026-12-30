"""SMF Type 1 writer. Return bytes only after independent verification."""
import struct
from .models import PPQ,MAX_BYTES,validate_score
from .scales import key_info
from .errors import MidiError

def _vlq(n):
    if type(n) is not int or not 0<=n<=0x0fffffff:
        raise MidiError("VLQ out of range")
    out=[n&127]
    while n>>7:
        n>>=7
        out.append((n&127)|128)
    return bytes(reversed(out))

def _meta(kind,data):
    return bytes((255,kind))+_vlq(len(data))+data

def _chunk(events,end):
    data=bytearray()
    last=0
    for tick,_,_,payload in sorted(events,key=lambda e:e[:3]):
        data.extend(_vlq(tick-last))
        data.extend(payload)
        last=tick
    data.extend(_vlq(end-last))
    data.extend(b"\xff\x2f\x00")
    return b"MTrk"+struct.pack(">I",len(data))+bytes(data)

def meter_event(meter):
    """Numerator, power of two, MIDI clocks per felt beat, 32nds per quarter."""
    return bytes((meter.numerator,meter.denominator.bit_length()-1,24*meter.beat_ticks//PPQ,8))

def export_midi(score):
    validate_score(score,for_midi=True)
    _,minor,sf,_=key_info(score.key.name)
    conductor=[(0,0,0,_meta(3,b"Conductor")),
               (0,1,0,_meta(0x58,meter_event(score.meter))),
               (0,2,0,_meta(0x59,bytes((sf&255,int(minor)))))]
    for t in score.tempos:
        us=(60000000+t.bpm//2)//t.bpm
        conductor.append((t.tick,3,0,_meta(0x51,us.to_bytes(3,"big"))))
    out=bytearray(b"MThd"+struct.pack(">IHHH",6,1,len(score.tracks)+1,PPQ))
    out.extend(_chunk(conductor,score.end_tick))
    for tr in score.tracks:
        events=[(0,0,0,_meta(3,tr.name.encode("ascii")))]
        if not tr.percussion:
            events.append((0,1,0,bytes((0xc0|tr.channel,tr.program))))
        for n in tr.notes:
            events.append((n.start_tick,3,n.pitch,bytes((0x90|tr.channel,n.pitch,n.velocity))))
            events.append((n.start_tick+n.dur_tick,2,n.pitch,bytes((0x80|tr.channel,n.pitch,0))))
        out.extend(_chunk(events,score.end_tick))
        if len(out)>MAX_BYTES:
            raise MidiError("MIDI byte budget exceeded")
    data=bytes(out)
    from .validate import validate_midi
    validate_midi(data,score)
    return data
