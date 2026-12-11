"""Exercise the actual unittest result lifecycle, including mutable IDs and subtests."""
import copy,io,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_identity as n

def execute(*cases):
    suite=unittest.TestSuite(cases);registry=n.Registry(suite)
    result=unittest.TextTestRunner(stream=io.StringIO(),verbosity=2,resultclass=registry.resultclass()).run(suite)
    return result,result.snapshot(),registry

class Identity(unittest.TestCase):
    def case(self,body,setup=lambda self:None,teardown=lambda self:None):
        return type("Example",(unittest.TestCase,),dict(setUp=setup,tearDown=teardown,test_run=body))("test_run")
    def test_mutated_id(self):
        t=self.case(lambda self:self.assertEqual(self.id,"synthetic UUID"),lambda self:setattr(self,"id","synthetic UUID"))
        name=t.id();res,r,reg=execute(t);self.assertEqual(r["discovered"],[name]);self.assertEqual(r["outcomes"][0]["id"],name);n.validate_success(r)
    def test_mutated_id_in_teardown(self):
        t=self.case(lambda self:None,teardown=lambda self:setattr(self,"id",None));_,r,_=execute(t);n.validate_success(r)
    def test_skip_after_mutation(self):
        t=self.case(lambda self:self.skipTest("reason"),lambda self:setattr(self,"id","request"))
        _,r,_=execute(t);self.assertEqual(r["skipped"],1);n.validate_success(r)
    def test_setup_error_after_mutation(self):
        def setup(self):self.id="request";raise RuntimeError("setup")
        _,r,_=execute(self.case(lambda self:None,setup));self.assertEqual(r["error"],1);self.assertEqual(r["outcomes"][0]["status"],"error")
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_assertion_failure_after_mutation(self):
        _,r,_=execute(self.case(lambda self:self.fail("assert"),lambda self:setattr(self,"id","request")))
        self.assertEqual(r["failure"],1);self.assertEqual(r["outcomes"][0]["status"],"failure")
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_error_after_mutation(self):
        def body(self):raise RuntimeError("error")
        _,r,_=execute(self.case(body,lambda self:setattr(self,"id","request")));self.assertEqual(r["error"],1)
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_subtest_success(self):
        def body(self):
            for i in range(3):
                with self.subTest(i=i):self.assertLess(i,3)
        _,r,_=execute(self.case(body,lambda self:setattr(self,"id","request")));self.assertEqual(len(r["outcomes"][0]["subtests"]),3);n.validate_success(r)
    def test_subtest_failures(self):
        def body(self):
            for i in range(2):
                with self.subTest(i=i):self.fail("sub")
        _,r,_=execute(self.case(body,lambda self:setattr(self,"id","request")))
        self.assertEqual(r["failure"],2);self.assertEqual(len(r["outcomes"][0]["subtests"]),2)
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_subtest_error(self):
        def body(self):
            with self.subTest(k="x"):raise RuntimeError("sub")
        _,r,_=execute(self.case(body,lambda self:setattr(self,"id","request")));self.assertEqual(r["error"],1)
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_two_subtest_skips_counted_separately(self):
        def body(self):
            for i in range(3):
                with self.subTest(i=i):
                    if i<2:self.skipTest("skip "+str(i))
        _,r,_=execute(self.case(body,lambda self:setattr(self,"id","request")))
        self.assertEqual((r["skipped"],r["unittest_skipped"]),(1,2));n.validate_success(r)
    def test_direct_skip_after_successful_subtest(self):
        def body(self):
            with self.subTest(i=1):self.assertTrue(True)
            self.skipTest("later skip")
        _,r,_=execute(self.case(body,lambda self:setattr(self,"id","request")))
        self.assertEqual((r["skipped"],r["unittest_skipped"]),(1,1));n.validate_success(r)
    def test_expected_failure_not_qualified(self):
        _,r,_=execute(self.case(unittest.expectedFailure(lambda self:self.fail("known"))));self.assertEqual(r["expected_failures"],1)
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_unexpected_success_not_qualified(self):
        _,r,_=execute(self.case(unittest.expectedFailure(lambda self:None)));self.assertEqual(r["unexpected_successes"],1)
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_fixture_error_no_fabricated_method(self):
        class Fixture(unittest.TestCase):
            @classmethod
            def setUpClass(cls):raise RuntimeError("fixture")
            def test_run(self):pass
        _,r,_=execute(Fixture("test_run"));self.assertEqual(len(r["fixture_events"]),1);self.assertEqual(len(r["missing"]),1)
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_duplicate_object(self):
        t=self.case(lambda self:None)
        with self.assertRaises(ValueError):n.Registry(unittest.TestSuite([t,t]))
    def test_duplicate_id_distinct_objects(self):
        t=self.case(lambda self:None)
        with self.assertRaises(ValueError):n.Registry(unittest.TestSuite([t,type(t)("test_run")]))
    def test_frozen_registry_retains_object(self):
        t=self.case(lambda self:None);_,r,reg=execute(t);self.assertEqual(reg.lookup(t),r["discovered"][0])
    def test_unknown_callback_cannot_qualify(self):
        res,r,_=execute(self.case(lambda self:None));res.record(self.case(lambda self:None),"ok")
        with self.assertRaises(ValueError):n.validate_success(res.snapshot())
    def test_late_django_teardown_error(self):
        t=self.case(lambda self:None);res,r,_=execute(t)
        try:raise RuntimeError("post_teardown")
        except RuntimeError:res.addError(t,sys.exc_info())
        q=res.snapshot();self.assertEqual(q["outcomes"][0]["status"],"error");self.assertEqual(q["error"],1)
        with self.assertRaises(ValueError):n.validate_success(q)
    def test_early_django_setup_error(self):
        t=self.case(lambda self:None);reg=n.Registry(unittest.TestSuite([t]));res=n.Result(io.StringIO(),True,1,registry=reg)
        try:raise RuntimeError("pre_setup")
        except RuntimeError:res.addError(t,sys.exc_info())
        r=res.snapshot();self.assertEqual(r["started"],[]);self.assertEqual(r["outcomes"][0]["status"],"error")
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_receipt_tampering(self):
        _,r,_=execute(self.case(lambda self:None));n.validate_success(r)
        for key,value in (("started",[]),("stopped",[]),("tests",2),("unittest_skipped",1),("missing",["x"]),("diagnostics",["x"])):
            q=copy.deepcopy(r);q[key]=value
            with self.assertRaises(ValueError):n.validate_success(q)
        q=copy.deepcopy(r);q["outcomes"][0]["events"]*=2
        with self.assertRaises(ValueError):n.validate_success(q)
        q=copy.deepcopy(r);q["outcomes"][0]["status"]="skip"
        with self.assertRaises(ValueError):n.validate_success(q)
    def test_missing_terminal(self):
        _,r,_=execute(self.case(lambda self:None));r["outcomes"][0]["events"]=[]
        with self.assertRaises(ValueError):n.validate_success(r)
    def test_nested_suite(self):
        a=self.case(lambda self:None);b=type("Other",(unittest.TestCase,),{"test_run":lambda self:None})("test_run")
        suite=unittest.TestSuite([unittest.TestSuite([a]),unittest.TestSuite([b])]);reg=n.Registry(suite)
        res=unittest.TextTestRunner(stream=io.StringIO(),resultclass=reg.resultclass()).run(suite);n.validate_success(res.snapshot());self.assertEqual(res.testsRun,2)
if __name__=="__main__":unittest.main(verbosity=2)
