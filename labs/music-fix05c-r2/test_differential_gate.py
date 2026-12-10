"""Self-tests for the independent observation gate."""
import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location("differential_gate",Path(__file__).with_name("differential_gate.py"))
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
def rows(tree):
    data=[]
    for case in sorted(g.CASES):
        if case=="positive":
            p={"exception":None,"digest":"a"*64};s={**p,"bytes":123}
        else:
            p={"exception":"ValueError","message":"invalid canonical V2 score" if case=="surrogate" else "V2 canonical text required","queries":0}
            if tree=="fix05c":
                s={"exception":"IntegrityFailure","message":"stored score integrity check failed","queries":0}
            else:
                s={"exception":"UnicodeEncodeError" if case=="surrogate" else "AttributeError","message":"surrogates not allowed" if case=="surrogate" else "has no attribute 'encode'","queries":0}
        data.append({"backend":"sqlite","tree":tree,"case":case,"public":p,"stored":s,"unchanged":True})
    return data
class DifferentialGateTests(unittest.TestCase):
    def test_candidate(self): self.assertEqual(g.check_observations(rows("fix05c"),"sqlite","fix05c")["bytes"],123)
    def test_parent_defect(self): self.assertEqual(g.check_observations(rows("fix05b"),"sqlite","fix05b")["bytes"],123)
    def reject(self,r,tree="fix05c"):
        with self.assertRaises(ValueError):g.check_observations(r,"sqlite",tree)
    def test_missing(self): self.reject(rows("fix05c")[:-1])
    def test_duplicate(self):
        r=rows("fix05c");r[-1]=r[0];self.reject(r)
    def test_candidate_raw_error(self):
        r=rows("fix05c");r[0]["stored"]["exception"]="AttributeError";self.reject(r)
    def test_candidate_accepts_invalid(self):
        r=rows("fix05c");r[0]["stored"]["exception"]=None;self.reject(r)
    def test_parent_unexpected_normalization(self):
        r=rows("fix05b");r[0]["stored"]["exception"]="IntegrityFailure";self.reject(r,"fix05b")
    def test_mutation(self):
        r=rows("fix05c");r[0]["unchanged"]=False;self.reject(r)
    def test_query_on_negative(self):
        r=rows("fix05c");r[0]["stored"]["queries"]=1;self.reject(r)
    def test_wrong_backend(self):
        r=rows("fix05c");r[0]["backend"]="pg18";self.reject(r)
    def test_message(self):
        r=rows("fix05c");r[0]["stored"]["message"]="unexpected";self.reject(r)
    def test_public_exception(self):
        r=rows("fix05c");r[0]["public"]["exception"]="AttributeError";self.reject(r)
if __name__=="__main__":unittest.main(verbosity=2)
