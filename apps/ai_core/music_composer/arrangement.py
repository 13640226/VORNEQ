"""Section layout and accompaniment for the local composer."""
from types import MappingProxyType
from .models import Section, Track, Note, PPQ, note_key
from .harmony import voicing, bass_pitch
from .rhythm import drums

PROGRAMS=MappingProxyType({"classical":(0,48,42,46),"pop":(0,4,33,24),"ambient":(73,89,38,10),"jazz":(65,0,32,11)})

def sections(bars):
    if bars<4:
        return (Section("A",0,bars),)
    # A, contrasting B, recapitulation, coda; cover every bar exactly.
    a=bars//3
    b=bars//3
    tail=max(1,bars//8)
    sizes=(("A",a),("B",b),("A-return",bars-a-b-tail),("Coda",tail))
    out=[]
    pos=0
    for name,size in sizes:
        if size:
            out.append(Section(name,pos,size))
            pos+=size
    return tuple(out)

def tracks(spec,chords,melody_notes,rng):
    harm=[]
    bass=[]
    arp=[]
    drum=[]
    prev=()
    bass_prev=43
    bar_ticks=spec.meter*PPQ
    for chord in chords:
        start=chord.bar*bar_ticks
        voiced=voicing(chord,prev)
        prev=voiced
        hits=(0,2*PPQ) if spec.style=="pop" and spec.meter==4 else (0,)
        for i,tick in enumerate(hits):
            length=(hits[i+1] if i+1<len(hits) else bar_ticks)-tick
            for pitch in voiced:
                harm.append(Note(pitch,61+rng.pick((0,3,6)),start+tick,max(1,length-20)))
        for beat in range(spec.meter):
            pitch=bass_pitch(chord,bass_prev,fifth=beat%2==1 and spec.style!="ambient")
            bass_prev=pitch
            bass.append(Note(pitch,69+(5 if beat==0 else 0),start+beat*PPQ,PPQ-35))
        for eighth in range(spec.meter*2):
            pitch=voiced[eighth%len(voiced)]+12
            arp.append(Note(pitch,55+rng.pick((0,2,5)),start+eighth*240,200))
        drum.extend(drums(spec,chord.bar))
    progs=PROGRAMS[spec.style]
    rows=(("Melody",0,progs[0],melody_notes,False),
          ("Harmony",1,progs[1],harm,False),("Bass",2,progs[2],bass,False),
          ("Arpeggio",3,progs[3],arp,False),("Drums",9,0,drum,True))
    return tuple(Track(n,c,p,tuple(sorted(notes,key=note_key)),d) for n,c,p,notes,d in rows)
