"""Deterministic diatonic harmony; no external music corpus."""
from types import MappingProxyType
from .models import Chord
from .scales import key_info, nearest_pitch

PROGRESSIONS=MappingProxyType({
    "classical":((0,3,1,4),(0,5,3,4)),
    "pop":((0,4,5,3),(5,3,0,4)),
    "ambient":((0,5,3,0),(3,0,5,4)),
    "jazz":((1,4,0,5),(3,6,2,5)),
})

def chords(spec,sections):
    _,_,_,scale=key_info(spec.key)
    count=4 if spec.style=="jazz" else 3
    out=[]
    for idx,sec in enumerate(sections):
        pattern=PROGRESSIONS[spec.style][idx%2]
        for offset in range(sec.bars):
            bar=sec.start_bar+offset
            degree=pattern[offset%len(pattern)]
            if bar in (0,spec.bars-1):
                degree=0
            elif bar==spec.bars-2:
                degree=4
            out.append(Chord(bar,degree,tuple(scale[(degree+2*i)%7] for i in range(count))))
    return tuple(out)

def voicing(chord, previous):
    # A compact inversion chosen for smooth voice leading.
    options=[]
    pcs=chord.pitch_classes
    for inversion in range(len(pcs)):
        order=pcs[inversion:]+pcs[:inversion]
        for root in range(48,64):
            if root%12!=order[0]:
                continue
            notes=[root]
            for pc in order[1:]:
                n=notes[-1]+1
                while n%12!=pc:
                    n+=1
                notes.append(n)
            if notes[-1]>76:
                continue
            cost=sum(abs(a-b) for a,b in zip(notes,previous)) if previous else abs(root-55)
            options.append((cost,tuple(notes)))
    return min(options)[1]

def bass_pitch(chord, previous, fifth=False):
    return nearest_pitch(chord.pitch_classes[2 if fifth else 0],previous,36,55)
