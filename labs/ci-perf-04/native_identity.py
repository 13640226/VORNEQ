"""Frozen discovery identity and faithful unittest event accounting.

No product test is modified. Keep strong references to discovered instances; never
call their mutable id() after discovery. Django may report setup errors before
startTest or teardown errors after stopTest; finalize only after the whole suite.
"""
import unittest
from functools import partial

def need(ok,msg):
    if not ok:raise ValueError(msg)

def leaves(suite):
    if isinstance(suite,unittest.TestSuite):
        for test in suite:yield from leaves(test)
    else:yield suite

class Registry:
    def __init__(self,suite):
        self.by_object={};names=set()
        for test in leaves(suite):
            key=id(test)
            need(key not in self.by_object,"duplicate discovered object")
            name=test.id()
            need(isinstance(name,str) and bool(name) and name not in names,"duplicate/invalid discovered ID")
            self.by_object[key]=(test,name);names.add(name)
        need(bool(names),"empty discovered suite")
        self.ids=sorted(names)
    def lookup(self,test):
        pair=self.by_object.get(id(test))
        return pair[1] if pair is not None and pair[0] is test else None
    def resultclass(self):return partial(Result,registry=self)

PRIORITY={"ok":0,"skip":1,"expected_failure":2,"unexpected_success":3,"failure":4,"error":5}
def row(name,events,subtests):
    all_events=events+subtests
    need(bool(all_events),"no terminal outcome")
    strongest=max(all_events,key=lambda x:PRIORITY[x["status"]])
    return dict(id=name,status=strongest["status"],reason=strongest["reason"],
                events=events,subtests=subtests)

class Result(unittest.TextTestResult):
    def __init__(self,*args,registry,**kwargs):
        super().__init__(*args,**kwargs);self.registry=registry
        self.direct={k:[] for k in registry.ids};self.sub={k:[] for k in registry.ids}
        self.started=[];self.stopped=[];self.fixture_events=[];self.diagnostics=[]
    def lifecycle(self,test,phase):
        name=self.registry.lookup(test)
        if name is None:self.diagnostics.append("unregistered "+phase)
        else:
            target=self.started if phase=="start" else self.stopped
            if name in target:self.diagnostics.append("duplicate "+phase+" "+name)
            if phase=="stop" and name not in self.started:self.diagnostics.append("stop before start "+name)
            target.append(name)
    def startTest(self,test):
        self.lifecycle(test,"start");super().startTest(test)
    def stopTest(self,test):
        self.lifecycle(test,"stop");super().stopTest(test)
    def record(self,test,status,reason="",subtest=None):
        e=dict(status=status,reason=str(reason));name=self.registry.lookup(test)
        if name is None:
            self.fixture_events.append(dict(**e,subject=str(test)))
        elif subtest is None:self.direct[name].append(e)
        else:self.sub[name].append(dict(**e,label=str(subtest)))
    def addSuccess(self,test):
        super().addSuccess(test);self.record(test,"ok")
    def addSkip(self,test,reason):
        super().addSkip(test,reason)
        if isinstance(test,unittest.case._SubTest):self.record(test.test_case,"skip",reason,subtest=test)
        else:self.record(test,"skip",reason)
    def addFailure(self,test,err):
        super().addFailure(test,err);self.record(test,"failure")
    def addError(self,test,err):
        super().addError(test,err);self.record(test,"error")
    def addExpectedFailure(self,test,err):
        super().addExpectedFailure(test,err);self.record(test,"expected_failure")
    def addUnexpectedSuccess(self,test):
        super().addUnexpectedSuccess(test);self.record(test,"unexpected_success")
    def addSubTest(self,test,subtest,err):
        super().addSubTest(test,subtest,err)
        status="ok" if err is None else ("failure" if issubclass(err[0],test.failureException) else "error")
        self.record(test,status,subtest=subtest)
    def snapshot(self):
        rows=[];missing=[]
        for name in self.registry.ids:
            if self.direct[name] or self.sub[name]:
                rows.append(row(name,self.direct[name],self.sub[name]))
            else:missing.append(name)
        return dict(identity_schema="frozen-discovery-v1",discovered=self.registry.ids,outcomes=rows,
                    started=sorted(self.started),stopped=sorted(self.stopped),missing=missing,
                    fixture_events=self.fixture_events,diagnostics=self.diagnostics,
                    tests=self.testsRun,skipped=sum(x["status"]=="skip" for x in rows),
                    unittest_skipped=len(self.skipped),failure=len(self.failures),error=len(self.errors),
                    expected_failures=len(self.expectedFailures),unexpected_successes=len(self.unexpectedSuccesses))

def validate_success(r):
    """Fail closed on lifecycle/coverage, event inconsistency or any unsuccessful result."""
    need(r["identity_schema"]=="frozen-discovery-v1","identity schema")
    ids=r["discovered"];rows=r["outcomes"]
    need(isinstance(ids,list) and bool(ids) and all(isinstance(x,str) and x for x in ids)
         and ids==sorted(set(ids)),"discovery inventory")
    need(r["started"]==r["stopped"]==ids and r["missing"]==r["fixture_events"]==r["diagnostics"]==[],"incomplete/invalid lifecycle")
    need(type(r["tests"]) is int and len(ids)==r["tests"] and [x["id"] for x in rows]==ids,"test inventory")
    need(all(type(r[k]) is int and r[k]==0 for k in ("failure","error","expected_failures","unexpected_successes")),"native test failure")
    skips=0
    for x in rows:
        ev=x["events"];sub=x["subtests"]
        need(isinstance(ev,list) and isinstance(sub,list) and len(ev)<=1,"duplicate terminal callback")
        need(all(set(e)=={"status","reason"} and e["status"] in ("ok","skip") and isinstance(e["reason"],str) for e in ev),"invalid direct event")
        need(all(set(e)=={"status","reason","label"} and e["status"] in ("ok","skip") and isinstance(e["reason"],str) and isinstance(e["label"],str) and e["label"] for e in sub),"invalid subtest event")
        need(bool(ev) or any(e["status"]=="skip" for e in sub),"missing terminal callback")
        need(not (ev and ev[0]["status"]=="ok" and any(e["status"]=="skip" for e in sub)),"contradictory success")
        need(x==row(x["id"],ev,sub),"derived outcome mismatch")
        skips+=sum(e["status"]=="skip" for e in ev+sub)
    need(type(r["skipped"]) is int and r["skipped"]==sum(x["status"]=="skip" for x in rows),"skip inventory")
    need(type(r["unittest_skipped"]) is int and r["unittest_skipped"]==skips,"unittest skip event inventory")
