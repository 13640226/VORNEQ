"""Integer tick patterns; no real-time scheduling or audio."""
from .models import PPQ, Note

def melody_pattern(style,meter,variation):
    if style=="ambient":
        return [(0,PPQ*2),(PPQ*2,PPQ*(meter-2))]
    if style=="pop" and variation%2:
        return [(0,240),(240,240)]+[(i*PPQ,PPQ) for i in range(1,meter)]
    if style=="jazz":
        return [(i*PPQ+j,d) for i in range(meter) for j,d in ((0,320),(320,160))]
    return [(i*PPQ,PPQ) for i in range(meter)]

def drums(spec,bar):
    start=bar*spec.meter*PPQ
    notes=[]
    for beat in range(spec.meter):
        tick=start+beat*PPQ
        if spec.style=="ambient":
            if beat==0:
                notes.append(Note(36,52,tick,90))
            continue
        if beat==0 or (spec.meter==4 and beat==2):
            notes.append(Note(36,78,tick,90))
        if beat==1 or (spec.meter==4 and beat==3):
            notes.append(Note(38,65 if spec.style=="classical" else 82,tick,90))
        notes.append(Note(42,47,tick,70))
        if spec.style in ("pop","jazz"):
            notes.append(Note(42,35,tick+240,70))
    return notes
