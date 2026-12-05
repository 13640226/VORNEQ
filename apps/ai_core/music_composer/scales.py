"""Western key signatures and pitch classes; no audio or imported corpus."""
from types import MappingProxyType
from .errors import ComposerError

_MAJOR = ("Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#")
_MINOR = ("Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#", "G#", "D#", "A#")
_PC = MappingProxyType({"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11})
KEYS = tuple(k+" major" for k in _MAJOR)+tuple(k+" minor" for k in _MINOR)

def key_info(name):
    if type(name) is not str or name not in KEYS:
        raise ComposerError("unsupported Western key")
    tonic, mode = name.split()
    minor = mode == "minor"
    signature = (_MINOR if minor else _MAJOR).index(tonic)-7
    pc = (_PC[tonic[0]] + (1 if tonic.endswith("#") else -1 if tonic.endswith("b") else 0)) % 12
    intervals = (0,2,3,5,7,8,10) if minor else (0,2,4,5,7,9,11)
    return pc, minor, signature, tuple((pc+i)%12 for i in intervals)

def nearest_pitch(pc, target, low, high):
    pitches = [p for p in range(low,high+1) if p%12 == pc]
    if not pitches:
        raise ComposerError("empty pitch range")
    return min(pitches, key=lambda p:(abs(p-target),p))
