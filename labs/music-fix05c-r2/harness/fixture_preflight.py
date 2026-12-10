"""Pure contract preflight using the actual shared fixture, before Django tests."""
import hashlib
import json
import sys
import unicodedata
from dataclasses import replace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from r2tests.fixture import make_score, UNICODE_TITLE
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.errors import CoreError
from apps.ai_core.music_core.score import validate_score, new_version, ScoreVersion
def main():
    variants = [(1,64,UNICODE_TITLE),(1,65,UNICODE_TITLE),(1,73,UNICODE_TITLE),
                (1,90,UNICODE_TITLE),(2,64,"foreign")]
    results=[]
    for owner,n,title in variants:
        score=make_score(owner,notes=n,title=title)
        validate_score(score)
        raw=serialize.dumps(score)
        assert serialize.loads(raw)==score
        assert serialize.dumps(serialize.loads(raw))==raw
        assert score.title==title and unicodedata.is_normalized("NFC",score.title)
        assert all(t.name.isascii() for t in score.tracks)
        assert sum(len(t.events) for t in score.tracks)==2*n
        ver=new_version(score,None)
        assert ScoreVersion(ver.version_id,ver.parent_id,score)==ver
        results.append({"notes_per_track":n,"owner":owner,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()})
    s=make_score(1)
    first=new_version(s,None)
    second=new_version(make_score(1,notes=65),first)
    third=new_version(make_score(1,notes=73),second)
    assert second.parent_id==first.version_id and third.parent_id==second.version_id
    def denied(call,code):
        try: call()
        except CoreError as exc:
            assert str(exc)==code,(str(exc),code)
        else: raise AssertionError("contract unexpectedly accepted invalid data")
    denied(lambda:replace(s.tracks[0],name="Track فارسی"),"TRACK_INVALID")
    denied(lambda:replace(s,title="R2 synthe\u0301tic"),"SCORE_INVALID")
    # Positive field must survive exactly; the negative fixture substitutions must alter canonical bytes.
    raw=serialize.dumps(s).decode("utf-8")
    assert s.title==UNICODE_TITLE and "R2 synthetic" in raw
    for bad in (raw.replace("R2 synthetic","R2 synthe\u0301tic",1),
                raw.replace("R2 synthetic","R2 \ud800",1)):
        assert bad!=raw
    print(json.dumps({"result":"FIXTURE_CONTRACT_PREFLIGHT_PASS","variants":results,
                      "version_chain":3,"negative_contracts":2,"unicode_title":True},ensure_ascii=True))
if __name__=="__main__":main()
