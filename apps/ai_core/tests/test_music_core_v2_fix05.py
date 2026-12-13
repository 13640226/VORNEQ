"""Independent review remediation; synthetic-only resource policy."""
import hashlib
import unittest
from dataclasses import replace
from unittest.mock import patch
from apps.ai_core.music_core import *
from apps.ai_core.music_core import serialize, limits
from apps.ai_core.music_core.registry import RecordMeta, ModeProfile, VoiceFamily, DeviceCapability
from apps.ai_core.music_core.taxonomy import core_registry
from apps.ai_core.tests.test_music_core_v2 import score, note, T

META = RecordMeta((("en", "Synthetic"),), SYNTHETIC_OWNER)
def mode(i, parents=()):
    return ModeProfile("vorneq:mode:m%d"%i, META, (("C","vorneq:accidental:natural"),), parents=parents)
def family(i, parent=None):
    return VoiceFamily("vorneq:family:f%05d"%i,META,parent)
def fid(i):
    return "vorneq:family:f%05d"%i

class Fix05Tests(unittest.TestCase):
    def test_mode_cycle_and_diamond(self):
        a,b,c=mode(0,("vorneq:mode:m1",)),mode(1,("vorneq:mode:m2",)),mode(2,("vorneq:mode:m0",))
        with self.assertRaisesRegex(CoreError,"REGISTRY_CYCLE"):Registry((a,b,c))
        with self.assertRaisesRegex(CoreError,"REGISTRY_CYCLE"):loads(dumps((a,b,c)).replace(b'"root":[',b'"root":{"@":"Registry","f":[[',1).replace(b'],"version":2}',b']]},"version":2}',1))
        r=Registry((mode(0),mode(1,("vorneq:mode:m0",)),mode(2,("vorneq:mode:m0",)),mode(3,("vorneq:mode:m1","vorneq:mode:m2"))))
        self.assertEqual(loads(dumps(r)),r)
    def test_family_long_chain_and_cycle(self):
        items=tuple(family(i,None if i==0 else fid(i-1)) for i in range(6000))
        self.assertEqual(len(Registry(items)),6000)
        with self.assertRaisesRegex(CoreError,"REGISTRY_CYCLE"):Registry((replace(items[0],parent_id=fid(5999)),)+items[1:])
    def test_capability_is_not_permission(self):
        d=core_registry().get("device.yamaha.genos:device:genos")
        self.assertTrue(d.declares_output_support("NOTE"))
        for state in ("UNVERIFIED","GENERIC_COMPATIBLE","MOCK_QUALIFIED","HARDWARE_QUALIFIED","RESTRICTED","UNSUPPORTED"):
            dev=replace(d,qualification_state=state)
            self.assertFalse(dev.may_send("NOTE"))
            self.assertFalse(dev.may_send("CC"))
            self.assertFalse(dev.may_send("UNRESTRICTED_SYSEX"))
        self.assertFalse(d.declares_output_support(None))
    def test_registry_normal_mutation_refused(self):
        r=core_registry()
        for attr in ("_records","_depth"):
            with self.assertRaisesRegex(CoreError,"REGISTRY_IMMUTABLE"):delattr(r,attr)
            with self.assertRaisesRegex(CoreError,"REGISTRY_IMMUTABLE"):setattr(r,attr,None)
        self.assertEqual(loads(dumps(r)),r)
    def test_aggregate_scalar_budget(self):
        raw=dumps(tuple(range(1000)))
        self.assertEqual(loads(raw),tuple(range(1000)))
        with patch.object(serialize,"MAX_DECODE_CHARGE",25000):
            with self.assertRaisesRegex(CoreError,"SERIAL_RESOURCE_BUDGET"):loads(raw)
    def test_aggregate_fast_note_budget(self):
        notes=tuple(note(T(i,4),60) for i in range(200))
        raw=dumps(notes)
        self.assertEqual(loads(raw),notes)
        with patch.object(serialize,"MAX_DECODE_CHARGE",100000):
            with self.assertRaisesRegex(CoreError,"SERIAL_RESOURCE_BUDGET"):loads(raw)
    def test_string_budget_and_escapes(self):
        vals=('quote"backslash\\', "a"*3000, chr(0x1f600), chr(0x200c))
        raw=dumps(vals)
        self.assertEqual(loads(raw),vals)
        with patch.object(serialize,"MAX_DECODE_CHARGE",16000):
            with self.assertRaisesRegex(CoreError,"SERIAL_RESOURCE_BUDGET"):loads(raw)
    def test_typed_array_early_bound(self):
        for tag,i in (("AutomationLane",2),("TempoMap",0),("MeterMap",0),("KeyMap",0),("TuningProfile",2),("StepPattern",2),("Step",6)):
            self.assertIn((tag,i),serialize._ARRAY_LIMITS)
        reader=serialize._Reader("[0,1,malformed]")
        with self.assertRaisesRegex(CoreError,"TEST_BUDGET"):reader.value(array_limit=(2,"TEST_BUDGET"))
    def test_existing_bytes(self):
        for obj in (score(),core_registry(),new_version(score()),SoundingPitch(5410000,9)):
            raw=dumps(obj)
            self.assertEqual(loads(raw),serialize._loads_reference(raw))
            self.assertEqual(digest(obj),hashlib.sha256(raw).hexdigest())
