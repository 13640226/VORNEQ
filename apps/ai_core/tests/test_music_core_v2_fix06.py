"""One-shot atomic Registry initialization, synthetic-only."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch
from apps.ai_core.music_core import CoreError, Registry, SYNTHETIC_OWNER, dumps, loads, digest
from apps.ai_core.music_core.registry import RecordMeta, VoiceFamily, ModeProfile
from apps.ai_core.music_core.taxonomy import core_registry

META=RecordMeta((("en","Synthetic"),),SYNTHETIC_OWNER)
A=VoiceFamily("vorneq:family:atomic-a",META)
B=VoiceFamily("vorneq:family:atomic-b",META,A.record_id)
BAD=VoiceFamily("vorneq:family:atomic-bad",META,"vorneq:family:missing")
def init_result(r, records):
    try:
        Registry.__init__(r,records)
        return "OK"
    except CoreError as e:
        return e.code

class Fix06Tests(unittest.TestCase):
    def test_valid_reinit_preserves_snapshot_and_hash(self):
        r=core_registry(); before=dumps(r); h=digest(r); state=r._snapshot()
        self.assertEqual(init_result(r,(A,)),"REGISTRY_IMMUTABLE")
        self.assertIs(r._snapshot(),state)
        self.assertEqual((dumps(r),digest(r)),(before,h))
    def test_invalid_reinit_never_validates_or_changes_state(self):
        r=Registry((A,B));before=dumps(r);state=r._snapshot()
        with patch.object(Registry,"_check_references",side_effect=AssertionError("must not validate")):
            for bad in ((BAD,),None,(),(A,A)):
                self.assertEqual(init_result(r,bad),"REGISTRY_IMMUTABLE")
        self.assertIs(r._snapshot(),state)
        self.assertEqual(dumps(r),before)
    def test_failed_first_init_sealed_and_unreadable(self):
        r=object.__new__(Registry)
        self.assertEqual(init_result(r,(BAD,)),"REGISTRY_DANGLING_REFERENCE")
        for fn in (lambda:len(r),r.ids,lambda:r.get(A.record_id),lambda:dumps(r),lambda:digest(r)):
            with self.assertRaisesRegex(CoreError,"REGISTRY_UNINITIALIZED"):fn()
        self.assertEqual(init_result(r,(A,)),"REGISTRY_IMMUTABLE")
    def test_concurrent_reinit_and_reader_hash(self):
        r=Registry((A,B));expected=digest(r);gate=Barrier(16)
        def run(i):
            gate.wait(timeout=10)
            if i%2:return init_result(r,(A,) if i%4==1 else (BAD,))
            return digest(r)
        with ThreadPoolExecutor(max_workers=16) as pool:
            got=list(pool.map(run,range(16)))
        self.assertEqual(got,[expected if i%2==0 else "REGISTRY_IMMUTABLE" for i in range(16)])
        self.assertEqual(digest(r),expected)
    def test_concurrent_initialization_single_winner(self):
        r=object.__new__(Registry);gate=Barrier(16)
        def run(i):
            gate.wait(timeout=10)
            return init_result(r,(A,) if i%2 else (A,B))
        with ThreadPoolExecutor(max_workers=16) as pool:
            got=list(pool.map(run,range(16)))
        self.assertEqual(got.count("OK"),1)
        self.assertEqual(got.count("REGISTRY_IMMUTABLE"),15)
        self.assertIn(len(r),(1,2))
        self.assertEqual(loads(dumps(r)),r)
    def test_no_partial_publication_during_validation(self):
        r=object.__new__(Registry);entered=Event();release=Event()
        original=Registry._check_references
        def delayed(index):
            entered.set()
            if not release.wait(10):raise RuntimeError("timeout")
            return original(index)
        with patch.object(Registry,"_check_references",side_effect=delayed):
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(init_result,r,(A,B))
                try:
                    self.assertTrue(entered.wait(10))
                    for fn in (r.ids,lambda:len(r),lambda:dumps(r),lambda:digest(r),lambda:r._depth):
                        with self.assertRaisesRegex(CoreError,"REGISTRY_UNINITIALIZED"):fn()
                    self.assertEqual(init_result(r,(A,)),"REGISTRY_IMMUTABLE")
                finally:release.set()
                self.assertEqual(future.result(timeout=10),"OK")
        self.assertEqual(len(r),2)
        self.assertEqual(loads(dumps(r)),r)
    def test_validation_exception_does_not_publish(self):
        r=object.__new__(Registry)
        with patch.object(Registry,"_genre_depths",side_effect=RuntimeError("synthetic interrupt")):
            with self.assertRaisesRegex(RuntimeError,"synthetic interrupt"):Registry.__init__(r,(A,B))
        with self.assertRaisesRegex(CoreError,"REGISTRY_UNINITIALIZED"):r.ids()
        self.assertEqual(init_result(r,(A,)),"REGISTRY_IMMUTABLE")
    def test_snapshot_normal_mutation_refused(self):
        r=Registry((A,B));before=dumps(r)
        for attr in ("_state","_records","_depth"):
            with self.assertRaisesRegex(CoreError,"REGISTRY_IMMUTABLE"):setattr(r,attr,None)
            with self.assertRaisesRegex(CoreError,"REGISTRY_IMMUTABLE"):delattr(r,attr)
        with self.assertRaises(TypeError):r._records[A.record_id]=B
        with self.assertRaises(TypeError):r._depth[A.record_id]=1
        self.assertEqual(dumps(r),before)
    def test_order_and_empty_registry_bytes(self):
        for records in ((),(A,B),(B,A)):
            r=Registry(records)
            self.assertEqual(loads(dumps(r)),r)
            self.assertEqual(dumps(Registry(tuple(reversed(records)))),dumps(r))
