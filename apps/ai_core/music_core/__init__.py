"""MUSIC-CORE-V2: unified music event, score, genre, style, voice and timeline
contracts (LAB). Pure Python, standard library only, no Django models, no I/O,
no network, no hardware access. `compat` bridges to C01/C02B and is imported
explicitly so the core stays independent of them.
"""
from .errors import CoreError
from .time import (DEFAULT_POLICY, EXTENDED_POLICY, KeyMap, KeyPoint, MeterMap, MeterPoint, MusicTime,
                   SyncPoint, TempoMap, TempoPoint, TimePolicy, ZERO)
from .pitch import EQUAL_TEMPERAMENT, NotatedPitch, SoundingPitch, TuningEntry, TuningProfile
from .events import (ControlEvent, MarkerEvent, MusicEvent, NoteEvent, PitchBendEvent, PressureEvent,
                     ProgramEvent, RawMidiEvent)
from .automation import AutomationLane, AutomationPoint, AutomationTarget
from .sequencer import ParameterLock, Step, StepPattern, expand
from .ownership import OwnerRef, Provenance, SYNTHETIC_OWNER
from .score import (ArrangementSection, ChordSymbol, InstrumentAssignment, Score, ScoreVersion, Track,
                    new_version, validate_score)
from .registry import Registry
from .serialize import digest, dumps, loads

VERSION = "music-core-v2-lab-1"
