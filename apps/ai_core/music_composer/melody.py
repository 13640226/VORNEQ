"""Versioned integer PRNG and motif-based diatonic melody."""
from .models import Note, PPQ
from .scales import key_info, nearest_pitch
from .rhythm import melody_pattern

class Rng:
    """Specified 32-bit LCG; musical variation, never cryptography."""
    def __init__(self,seed):
        self.state=seed
    def pick(self,values):
        self.state=(1664525*self.state+1013904223)&0xffffffff
        return values[(self.state>>8)%len(values)]

def melody(spec,chords,sections,rng):
    _,_,_,scale=key_info(spec.key)
    motif=tuple(rng.pick((-2,-1,0,1,2)) for _ in range(8))
    previous=67
    notes=[]
    for si,sec in enumerate(sections):
        for off in range(sec.bars):
            bar=sec.start_bar+off
            chord=chords[bar]
            pattern=melody_pattern(spec.style,spec.meter,off)
            for j,(tick,dur) in enumerate(pattern):
                ending=bar==spec.bars-1 and j==len(pattern)-1
                if ending:
                    pitch=nearest_pitch(chord.pitch_classes[0],previous,60,84)
                elif j==0 or tick%PPQ==0:
                    target=previous+motif[(off+j)%8]+(2 if si%2 else 0)
                    pitch=min((nearest_pitch(pc,target,60,84) for pc in chord.pitch_classes),
                              key=lambda p:(abs(p-target),p))
                else:
                    target=previous+rng.pick((-2,0,2))
                    pitch=min((nearest_pitch(pc,target,60,84) for pc in scale),key=lambda p:(abs(p-target),p))
                velocity=78+rng.pick((-7,-3,0,4,8))+(5 if j==0 else 0)
                length=dur if ending or spec.style=="ambient" else max(1,dur-30)
                notes.append(Note(pitch,velocity,bar*spec.meter*PPQ+tick,length))
                previous=pitch
    return notes
