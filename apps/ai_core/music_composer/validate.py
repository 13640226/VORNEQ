"""Independent bounded reader for C01 generated SMF subset, not public import."""
import hashlib
from .models import PPQ,MAX_BYTES,MAX_NOTES,MAX_TRACKS,validate_score
from .scales import key_info
from .errors import MidiError

class Cursor:
    def __init__(self,data):
        self.data=data
        self.pos=0
    def read(self,n):
        if type(n) is not int or n<0 or self.pos+n>len(self.data):
            raise MidiError("truncated chunk/event")
        out=self.data[self.pos:self.pos+n]
        self.pos+=n
        return out
    def number(self,n):
        return int.from_bytes(self.read(n),"big")
    def vlq(self):
        v=0
        for i in range(4):
            b=self.number(1)
            if i==0 and b==128:
                raise MidiError("noncanonical VLQ")
            v=(v<<7)|(b&127)
            if b<128:
                return v
        raise MidiError("VLQ exceeds four bytes")
    def done(self):
        return self.pos==len(self.data)

def _track(raw,index,end,budget):
    c=Cursor(raw)
    tick=0
    prev=(-1,-1,-1)
    meta=[]
    program=None
    notes=[]
    active={}
    channel=None
    count=0
    while not c.done():
        tick+=c.vlq()
        if tick>end:
            raise MidiError("event beyond score")
        status=c.number(1)
        if status==255:
            kind=c.number(1)
            n=c.vlq()
            if kind==0x2f:
                if n!=0 or tick!=end or not c.done() or active:
                    raise MidiError("invalid end of track or unpaired note")
                return meta,program,channel,tuple(sorted(notes)),count
            allowed={3:40,0x58:4,0x59:2,0x51:3} if index==0 else {3:40}
            if kind not in allowed or n>allowed[kind] or (kind!=3 and n!=allowed[kind]):
                raise MidiError("unapproved meta event")
            payload=c.read(n)
            priority={3:0,0x58:1,0x59:2,0x51:3}[kind]
            order=(tick,priority,0)
            meta.append((tick,kind,payload))
        elif index>0 and 0xc0<=status<=0xcf:
            ch=status&15
            val=c.number(1)
            if program is not None or tick!=0 or val>127:
                raise MidiError("invalid program event")
            program=val
            order=(tick,1,0)
            if channel is not None and channel!=ch:
                raise MidiError("channel change")
            channel=ch
        elif index>0 and (0x80<=status<=0x8f or 0x90<=status<=0x9f):
            ch=status&15
            pitch,velocity=c.read(2)
            if pitch>127 or velocity>127 or (channel is not None and channel!=ch):
                raise MidiError("bad note/channel")
            channel=ch
            if status&0xf0==0x90:
                if velocity==0 or pitch in active or count>=budget:
                    raise MidiError("invalid note-on or note budget")
                count+=1
                active[pitch]=(tick,velocity)
                order=(tick,3,pitch)
            else:
                if velocity!=0 or pitch not in active:
                    raise MidiError("invalid note-off")
                start,vel=active.pop(pitch)
                if start>=tick:
                    raise MidiError("nonpositive note duration")
                notes.append((start,pitch,tick-start,vel))
                order=(tick,2,pitch)
        else:
            raise MidiError("running status, SysEx or device command forbidden")
        if order<=prev:
            raise MidiError("noncanonical event ordering")
        prev=order
    raise MidiError("missing EOT")

def validate_midi(data,score):
    validate_score(score,for_midi=True)
    if type(data) is not bytes or not 14<=len(data)<=MAX_BYTES:
        raise MidiError("invalid byte budget")
    c=Cursor(data)
    if c.read(4)!=b"MThd" or c.number(4)!=6 or c.number(2)!=1:
        raise MidiError("not a Type 1 SMF")
    n=c.number(2)
    if n!=len(score.tracks)+1 or not 2<=n<=MAX_TRACKS+1 or c.number(2)!=PPQ:
        raise MidiError("header mismatch")
    _,minor,sf,_=key_info(score.key.name)
    expected_meta=[(0,3,b"Conductor"),(0,0x58,bytes((score.meter.numerator,2,24,8))),
                   (0,0x59,bytes((sf%256,int(minor))))]
    expected_meta.extend((t.tick,0x51,((60000000+t.bpm//2)//t.bpm).to_bytes(3,"big")) for t in score.tempos)
    total=0
    for i in range(n):
        if c.read(4)!=b"MTrk":
            raise MidiError("missing track chunk")
        raw=c.read(c.number(4))
        meta,program,channel,notes,count=_track(raw,i,score.end_tick,MAX_NOTES-total)
        if i==0:
            if meta!=expected_meta or notes or program is not None or channel is not None:
                raise MidiError("conductor mismatch")
        else:
            tr=score.tracks[i-1]
            expected=tuple(sorted((x.start_tick,x.pitch,x.dur_tick,x.velocity) for x in tr.notes))
            if (meta!=[(0,3,tr.name.encode("ascii"))] or program!=(None if tr.percussion else tr.program)
                    or channel!=tr.channel or notes!=expected):
                raise MidiError("track semantic mismatch")
        total+=count
    if not c.done():
        raise MidiError("trailing data")
    return {"format":1,"ppq":PPQ,"tracks":n,"notes":total,"end_tick":score.end_tick,
            "bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
