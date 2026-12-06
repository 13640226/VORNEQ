"""Transitive immutable values; no hostile reflection or real devices."""
import copy
import pickle
import unittest
from dataclasses import fields, replace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from apps.ai_core.music_core import *
from apps.ai_core.music_core import registry as r
from apps.ai_core.music_core.compat import IntakeSummary
from apps.ai_core.music_core.serialize import TYPES
from apps.ai_core.music_core.taxonomy import core_registry
from apps.ai_core.tests.test_music_core_v2 import score, track, note

M=r.RecordMeta((("en","Synthetic"),),SYNTHETIC_OWNER)
F=r.VoiceFamily("vorneq:family:immutable-a",M)
G=r.VoiceFamily("vorneq:family:immutable-b",M,F.record_id)
class EqMutable:
    def __eq__(self, other):
        return True

def samples():
    reg=core_registry()
    s=score()
    v=new_version(s)
    root=[reg,s,v,DEFAULT_POLICY,EXTENDED_POLICY,ZERO,EQUAL_TEMPERAMENT,
          NotatedPitch("C",4),TuningEntry("C","vorneq:accidental:koron",-5000),
          SyncPoint(ZERO,1),RawMidiEvent(bytes((144,60,100)),"Synthetic","session-1",1),
          ControlEvent(1,2),PitchBendEvent(0),PressureEvent(1),ProgramEvent(1),MarkerEvent("Synthetic"),
          AutomationLane("cc1",AutomationTarget("CC",1),(AutomationPoint(ZERO,1),)),
          StepPattern("vorneq:pattern:synthetic",MusicTime.of(1),(Step(SoundingPitch(600000),locks=(ParameterLock("vorneq:param:x",1),)),)),
          r.StyleRole("vorneq:role:generic","FIXED",0,1000000),
          r.StyleSection("vorneq:section:main","a",MusicTime.of(4),()),
          r.ArticulationSpec("vorneq:articulation:legato","LEGATO"),
          r.SysexTemplate("synthetic","f001f7","test"),
          r.LicenseRecord("vorneq:license:synthetic",M,"UNKNOWN","Synthetic"),
          r.UsagePolicy("vorneq:policy:synthetic",M,False,False,False,False,False,"OWNER_ONLY"),
          r.SoundSourceIdentity("vorneq:sound:synthetic",M,"USER_CREATED_SOUND","vorneq:policy:synthetic"),
          r.VoiceProfile("vorneq:voice:synthetic",M,F.record_id),
          r.Instrument("vorneq:instrument:synthetic",M,F.record_id,0,1000000),
          r.StyleProfile("vorneq:style:synthetic",M,("vorneq:genre:pop",),(r.StyleRole("vorneq:role:generic","FIXED",0,1000000),),(r.StyleSection("vorneq:section:main","a",MusicTime.of(4),()),)),
          r.GrooveProfile("vorneq:groove:synthetic",M,1,(100,)),
          r.ModeProfile("vorneq:mode:synthetic",M,(("C","vorneq:accidental:natural"),)),
          ArrangementSection("a","vorneq:section:main",ZERO,MusicTime.of(1)),
          ChordSymbol(ZERO,MusicTime.of(1),(0,4,7)),IntakeSummary("LAB_VALIDATED","OK","MIDI",1,1,ZERO,"a"*64)]
    seen={}
    def walk(x):
        if type(x) is Registry:
            for i in x.ids():walk(x.get(i))
        elif type(x) is tuple:
            for item in x:walk(item)
        elif hasattr(type(x),"__dataclass_fields__"):
            if type(x) in seen:return
            seen[type(x)]=x
            for f in fields(x):walk(getattr(x,f.name))
    for x in root:walk(x)
    return seen

class Fix07Tests(unittest.TestCase):
    def test_closed_inventory_every_constructor(self):
        seen=samples()
        self.assertEqual(set(seen),set(TYPES.values())|{RawMidiEvent,IntakeSummary})
        for cls,x in seen.items():
            with self.subTest(cls=cls.__name__):
                args=tuple(getattr(x,f.name) for f in fields(x))
                before=repr(x)
                for fn in (lambda:x.__init__(*args),lambda:cls.__init__(x,*args),
                           lambda:x.__setstate__(list(args)),lambda:cls.__new__(cls)):
                    with self.assertRaisesRegex(CoreError,"CONTRACT_IMMUTABLE"):fn()
                self.assertEqual(repr(x),before)
                self.assertEqual(cls(*args),x)
                self.assertEqual(replace(x),x)
    def test_copy_and_trusted_pickle_all_types(self):
        for cls,x in samples().items():
            with self.subTest(cls=cls.__name__):
                self.assertIs(copy.copy(x),x)
                self.assertIs(copy.deepcopy(x),x)
                for protocol in (0,pickle.HIGHEST_PROTOCOL):
                    back=pickle.loads(pickle.dumps(x,protocol=protocol))
                    self.assertEqual(back,x)
                    self.assertIsNot(back,x)
                    with self.assertRaisesRegex(CoreError,"CONTRACT_IMMUTABLE"):back.__setstate__([])
                if cls in TYPES.values():
                    raw=dumps(x);back=loads(raw)
                    self.assertEqual(back,x)
                    self.assertEqual(dumps(back),raw)
                    self.assertEqual(digest(back),digest(x))
    def test_registry_alias_and_nested_owner(self):
        owner=OwnerRef("synthetic","alias")
        m=r.RecordMeta((("en","Alias"),),owner)
        a=r.VoiceFamily("vorneq:family:alias-a",m)
        b=r.VoiceFamily("vorneq:family:alias-b",m,a.record_id)
        reg=Registry((a,b));raw=dumps(reg);h=digest(reg)
        for obj,args in ((a,("vorneq:family:renamed",m,None)),(m,((("en","Changed"),),owner)),(owner,("system","changed"))):
            with self.assertRaisesRegex(CoreError,"CONTRACT_IMMUTABLE"):obj.__init__(*args)
        self.assertEqual(dumps(reg),raw);self.assertEqual(digest(reg),h)
        self.assertEqual(loads(raw),reg)
        self.assertIs(copy.copy(reg),reg);self.assertIs(copy.deepcopy(reg),reg)
        self.assertEqual(pickle.loads(pickle.dumps(reg)),reg)
        with self.assertRaisesRegex(CoreError,"REGISTRY_IMMUTABLE"):reg.__setstate__([])
    def test_score_version_and_nested_event_aliases(self):
        s=score();v=new_version(s);raw=dumps(v);h=digest(v)
        e=s.tracks[0].events[0]
        for x in (v,s,s.provenance,s.provenance.owner,s.tracks[0],e,e.payload,e.at,e.payload.sounding,e.payload.duration):
            with self.assertRaisesRegex(CoreError,"CONTRACT_IMMUTABLE"):x.__init__()
            with self.assertRaisesRegex(CoreError,"CONTRACT_IMMUTABLE"):x.__setstate__([])
        self.assertEqual(dumps(v),raw);self.assertEqual(digest(v),h)
        self.assertEqual(loads(raw),v);self.assertEqual(new_version(s).version_id,v.version_id)
    def test_reject_mutable_leaf_types(self):
        for bad in ([],{},bytearray(),EqMutable()):
            for fn in (lambda:AutomationTarget("MIX",mix_param=bad),
                       lambda:ArrangementSection("a","vorneq:section:main",ZERO,MusicTime.of(1),variant=bad),
                       lambda:replace(score(),schema_version=bad),
                       lambda:IntakeSummary(bad,"OK",None,0,0,None,None),
                       lambda:IntakeSummary("LAB_VALIDATED","OK",bad,0,0,None,None)):
                with self.assertRaises(CoreError):fn()
    def test_concurrent_alias_reads_and_initializers(self):
        reg=Registry((F,G));raw=dumps(reg);h=digest(reg);gate=Barrier(16)
        def run(i):
            gate.wait(10)
            if i%2:
                for x in (F,G,M,M.owner):
                    with self.assertRaisesRegex(CoreError,"CONTRACT_IMMUTABLE"):x.__init__()
                return "denied"
            return digest(reg)
        with ThreadPoolExecutor(max_workers=16) as pool:
            got=list(pool.map(run,range(16)))
        self.assertEqual(got,[h if i%2==0 else "denied" for i in range(16)])
        self.assertEqual(dumps(reg),raw)
    def test_all_default_aliases_sealed(self):
        for x in (ZERO,DEFAULT_POLICY,EXTENDED_POLICY,EQUAL_TEMPERAMENT,SYNTHETIC_OWNER):
            raw=dumps(x)
            with self.assertRaisesRegex(CoreError,"CONTRACT_IMMUTABLE"):x.__init__()
            self.assertEqual(dumps(x),raw)
    def test_invalid_fresh_construction_and_replace(self):
        for fn in (lambda:MusicTime(-1,1),lambda:SoundingPitch(-1),lambda:replace(F,parent_id=F.record_id),
                   lambda:replace(score(),tracks=())):
            with self.assertRaises(CoreError):fn()
    def test_decoder_and_encoder_identity(self):
        reg=core_registry();s=score();v=new_version(s)
        for x in (reg,s,v,(s,v,reg)):
            raw=dumps(x);self.assertEqual(dumps(loads(raw)),raw)
