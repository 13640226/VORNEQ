"""R3-D-R1: disposable native PostgreSQL crash and durable read-only recovery.

The signed observations and existing witness authenticate an attempt, not a
deployment. A disk descriptor is never an admission credential; recovering
it cannot reserve, complete, retry, or reopen a consumed slot.
"""
import json
import os
import socket
import stat
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, fields
from datetime import timedelta
from pathlib import Path
from queue import Queue
from types import SimpleNamespace

import psycopg2

from bound_attempt_lab import (ADMIT, AUTH, INSPECT, UNKNOWN, Attempt, AttemptBridge,
    anchor, block_observed, checkpoint, complete_verified, connection, context, counts,
    denied, do_tx, execute, gov, guard as r3d_guard, observation, pid, query, reconcile,
    register, reject, require, revocation, xid)
from authenticated_admission_lab import attest
from apps.ai_ledger.call_authorization import authorized_paid_call, require_authorized_paid_call

MODE = "R3DR1_DISPOSABLE_ONLY"
CRASH = ("crash_committed", "crash_uncommitted", "crash_retained_barrier")
MAX = 1200000


def guard():
    r3d_guard()
    require(os.getenv("VORNEQ_R3DR1_LAB")==MODE,"R3DR1_LAB_ONLY")


def marker(name):
    print("R3DR1_PASS="+name,flush=True)


def sync_dir(root):
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_once(path,obj):
    data=attest.canonical(obj)
    require(len(data)<=MAX,"DESCRIPTOR_SIZE")
    # Exclusive publication; incomplete writes are never accepted as descriptors.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    sync_dir(path.parent)


def read_record(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as src:
        require(stat.S_ISREG(os.fstat(src.fileno()).st_mode),"DESCRIPTOR_NOT_FILE")
        data=src.read(MAX+1)
    require(len(data)<=MAX,"DESCRIPTOR_TOO_LARGE")
    obj=json.loads(data)
    require(attest.canonical(obj)==data,"DESCRIPTOR_NOT_CANONICAL")
    return obj


def descriptor(a,pair):
    return {"version":1,"attempt":asdict(a),
            "observations":[{"body":e.body.hex(),"mac":e.mac} for e in pair]}


def parse(external,obj):
    require(type(obj) is dict and set(obj)=={"version","attempt","observations"}
            and type(obj["version"]) is int and obj["version"]==1,"DESCRIPTOR_VERSION")
    raw=obj["attempt"]
    require(type(raw) is dict and set(raw)=={f.name for f in fields(Attempt)},"ATTEMPT_FIELDS")
    require(all(type(raw[f.name]) is (int if f.name in ("system","comment") else str)
                for f in fields(Attempt)),"ATTEMPT_TYPES")
    a=Attempt(**raw)
    require(a.auth==AUTH and str(uuid.UUID(a.op))==a.op and
            str(uuid.UUID(a.epoch))==a.epoch and str(int(a.xid))==a.xid and
            int(a.xid)>0 and a.system>0 and a.comment>0,"ATTEMPT_IDENTITY")
    require(type(obj["observations"]) is list and len(obj["observations"])==2,"OBSERVATIONS")
    pair=[]
    for e in obj["observations"]:
        require(type(e) is dict and set(e)=={"body","mac"} and
                type(e["body"]) is str and type(e["mac"]) is str,"ENVELOPE")
        raw=bytes.fromhex(e["body"])
        require(raw.hex()==e["body"],"ENVELOPE_ENCODING")
        pair.append(attest.Envelope(raw,e["mac"]))
    bridge=AttemptBridge(external,a.op,a.xid)
    require((bridge.epoch,bridge.system)==(a.epoch,a.system),"RESTART_AUTHORITY_CHANGED")
    # Reconstruct the historical signed proof at its authenticated observation
    # time; this is READ-ONLY, never used for admission freshness.
    x=bridge.trust.open(pair[1],attest.GITHUB,"github")
    s=bridge.trust.open(pair[0],attest.SUPERVISOR,"cutover")
    historical=max(gov.timestamp(x["observed_at"]),gov.timestamp(s["evidence"]["observed_at"]))
    binding,cid,_,e,native,_=bridge._validate_at(tuple(pair),historical)
    require((binding,cid,e.sha,native,e.digest())==
            (a.witness_binding(),a.comment,a.sha,a.native,a.governance),"DESCRIPTOR_PROOF_MISMATCH")
    checkpoint(external,a)
    return a


def recover_record(external,path):
    guard()
    try:
        a=parse(external,read_record(path))
        return reconcile(external,a)
    except (gov.Hold,psycopg2.Error,OSError,ValueError,TypeError,KeyError,AttributeError,
            OverflowError,AssertionError):
        return UNKNOWN


def egress():
    for host in ("pypi.org","github.com","1.1.1.1"):
        try:
            socket.create_connection((host,443),timeout=3).close()
        except OSError:
            continue
        raise AssertionError("EXTERNAL_EGRESS")
    marker("NEGATIVE_EGRESS")


def prepare(scenario,root):
    guard()
    require(scenario in CRASH,"CRASH_SCENARIO")
    loc=root/"witness"
    loc.mkdir()
    external=anchor.LabAnchor.bootstrap(loc)
    with connection("vdeploy_admit") as cur:
        bridge,pair,a=register(external,xid(cur))
        # Bind the original attempt durably BEFORE mutation.
        write_once(root/"attempt.json",descriptor(a,pair))
        require(parse(external,read_record(root/"attempt.json"))==a,"PRECRASH_DESCRIPTOR")
        require(reconcile(external,a)[0]=="IN_PROGRESS","PRECRASH_BOUND_XID")
        require(execute(cur,ADMIT,a.admit_args())==1,"PRECRASH_ADMIT")
        if scenario=="crash_uncommitted":
            require(reconcile(external,a)[0]=="IN_PROGRESS","PRECRASH_UNCOMMITTED")
            require(counts()==(1,0,0,0,0),"PRECRASH_UNCOMMITTED_VISIBILITY")
        else:
            cur.connection.commit()
            if scenario=="crash_retained_barrier":
                complete_verified(external,a)
                require(bridge.intent(pair,1)=="LAB_SEND_INTENT_ONLY","PRECRASH_INTENT")
                require(bridge.revoke(revocation(bridge))=="RECONCILIATION_REQUIRED","PRECRASH_REVOKE")
        result=reconcile(external,a)
        expected={"crash_committed":("COMMITTED",1,1,"ADMITTED",False),
                  "crash_uncommitted":("IN_PROGRESS",None,0,None,None),
                  "crash_retained_barrier":("COMMITTED",1,3,"RECONCILIATION_REQUIRED",True)}[scenario]
        require(result[:3]+result[4:]==expected,"PRECRASH_RESULT "+str(result))
        # READY is published only after authoritative pre-crash verification.
        write_once(root/"ready.json",{"scenario":scenario,"result":list(result),
                   "counts":list(counts()),"checkpoint":list(checkpoint(external,a)[:2])})
        print("R3DR1_READY="+scenario+" "+str(result),flush=True)
        # Host MUST kill PostgreSQL first and this coordinator second. If not,
        # abort the fixture: never allow normal commit of the uncommitted case.
        time.sleep(60)
        raise AssertionError("HOST_DID_NOT_CRASH_LAB")


def recover(scenario,root):
    guard()
    external=anchor.LabAnchor.open(root/"witness")
    obj=read_record(root/"attempt.json")
    a=parse(external,obj)
    if scenario=="crash_committed":
        # Explicitly cross the live observation TTL. A fresh coordinator
        # must reconstruct evidence after expiry, never re-authorize it.
        pair=tuple(attest.Envelope(bytes.fromhex(e["body"]),e["mac"]) for e in obj["observations"])
        bridge=AttemptBridge(external,a.op,a.xid)
        observed=gov.timestamp(bridge.trust.open(pair[1],attest.GITHUB,"github")["observed_at"])
        deadline=time.monotonic()+65
        while context()[2]<=observed+timedelta(seconds=61):
            require(time.monotonic()<deadline,"HISTORICAL_READBACK_WAIT_BOUND")
            time.sleep(.25)
        reject(lambda:bridge.validate(pair),gov.Hold)
        require(parse(external,obj)==a,"HISTORICAL_PROOF_AFTER_TTL")
        marker("EXPIRED_OBSERVATION_READBACK_ONLY")
    ready=read_record(root/"ready.json")
    require(ready["scenario"]==scenario,"SCENARIO_MISMATCH")
    result=recover_record(external,root/"attempt.json")
    require(list(checkpoint(external,a)[:2])==ready["checkpoint"],"WITNESS_CHANGED_ACROSS_CRASH")
    require(list(counts())==ready["counts"],"PERSISTENT_STATE_CHANGED_ACROSS_CRASH")
    if scenario=="crash_uncommitted":
        # Only a positive PG xid-abort observation can prove NOT_COMMITTED.
        require(result[0] in ("NOT_COMMITTED","UNKNOWN"),"UNSAFE_UNCOMMITTED_RESULT "+str(result))
        require(counts()==(1,0,0,0,0),"UNCOMMITTED_ROWS_RECOVERED")
        status=query("postgres","SELECT pg_xact_status(%s::xid8)",(a.xid,))[0]
        if status=="aborted":
            require(result[0]=="NOT_COMMITTED","PROVEN_ABORT_MISSING")
        else:
            require(result==UNKNOWN,"UNPROVEN_ABORT_CLASSIFICATION")
        print("R3DR1_CRASH_XID_STATUS="+str(status)+" OUTCOME="+result[0],flush=True)
    else:
        require(list(result)==ready["result"] and result[0]=="COMMITTED","DURABLE_RECEIPT_MISMATCH")
    reject(lambda:query("vdeploy_admit",ADMIT,a.admit_args()),psycopg2.Error,"R3C_ADMISSION_HOLD")
    require(recover_record(external,root/"attempt.json")==result,"READBACK_MUTATED")
    require(list(counts())==ready["counts"],"REPLAY_MUTATION")
    marker("FRESH_COORDINATOR_"+scenario.upper()+"_"+result[0])
    # Historical descriptor is not a new authorization. Mutated signed fields
    # and corrupted files must fail closed even when a real receipt exists.
    for field,replacement in (("xid",str(int(a.xid)+1)),("op",str(uuid.uuid4())),
                              ("head","0"*64),("sha","0"*40)):
        bad=descriptor(a,tuple(attest.Envelope(bytes.fromhex(e["body"]),e["mac"])
                              for e in obj["observations"]))
        bad["attempt"][field]=replacement
        path=root/("bad-"+field+".json")
        write_once(path,bad)
        require(recover_record(external,path)==UNKNOWN,"DESCRIPTOR_SUBSTITUTION "+field)
    obj["observations"][0]["mac"]="0"*64
    write_once(root/"bad-signature.json",obj)
    require(recover_record(external,root/"bad-signature.json")==UNKNOWN,"CORRUPTED_SIGNATURE")
    (root/"truncated.json").write_bytes(b'{"version":')
    require(recover_record(external,root/"truncated.json")==UNKNOWN,"TRUNCATED_DESCRIPTOR")
    require(list(counts())==ready["counts"],"CORRUPTION_MUTATED")
    marker("DURABLE_DESCRIPTOR_SUBSTITUTION_AND_CORRUPTION_DENIED")


def adversarial(scenario,root):
    loc=root/"witness"
    loc.mkdir()
    external=anchor.LabAnchor.bootstrap(loc)
    with connection("vdeploy_admit") as cur:
        bridge,pair,a=register(external,xid(cur))
        if scenario=="financial_reverse":
            # Synthetic structural ledger context only; no ledger mutation/SDK.
            reservation=SimpleNamespace(id=uuid.uuid4(),amount_micro=1)
            with authorized_paid_call(reservation,kind="image"):
                require(require_authorized_paid_call("image")==reservation.id,"SYNTHETIC_LEDGER_CONTEXT")
                reject(lambda:query("vdeploy_admit",ADMIT,(str(reservation.id),a.op,a.head,a.proof)),
                       psycopg2.Error)
            require(counts()==(1,0,0,0,0),"FINANCIAL_CONTEXT_NATIVE_MUTATION")
            marker("SYNTHETIC_FINANCIAL_RESERVATION_CANNOT_ADMIT")
            return
        if scenario=="search_path":
            cur.execute("SET LOCAL search_path=pg_temp,public")
            cur.execute("SAVEPOINT temp_probe")
            try:
                cur.execute("CREATE TEMP TABLE service(service_key text, environment text)")
                cur.execute("INSERT INTO pg_temp.service VALUES ('forged','production')")
                marker("TEMP_SHADOW_CREATED")
            except psycopg2.errors.InsufficientPrivilege:
                cur.execute("ROLLBACK TO SAVEPOINT temp_probe")
                marker("TEMP_SHADOW_ACL_DENIED")
            cur.execute("RELEASE SAVEPOINT temp_probe")
        require(execute(cur,ADMIT,a.admit_args())==1,"ADMIT")
        cur.connection.commit()
    before=reconcile(external,a)
    require(before[:3]==("COMMITTED",1,1),"INITIAL_RECEIPT")
    if scenario=="search_path":
        with connection("vdeploy_reader") as rd:
            rd.execute("SET LOCAL search_path=pg_temp,public")
            rd.execute(INSPECT,a.inspect_args())
            require(rd.fetchone()==before,"SEARCH_PATH_RECEIPT")
        for role in ("vdeploy_admit","vdeploy_ingest","vdeploy_reader","vdeploy_reconcile","vdeploy_public_probe"):
            denied(role,"CREATE TABLE public.operation_event(id int)")
        marker("RESTRICTED_SEARCH_PATH_AND_PUBLIC_SHADOW_DENIAL")
    elif scenario=="receipt_tamper":
        # Deliberate superuser corruption fixture, NOT a runtime capability.
        # Internal FK triggers stay enabled. User triggers restored atomically.
        with connection("postgres") as admin:
            admin.execute("ALTER TABLE vdeploy.operation_event DISABLE TRIGGER USER")
            admin.execute("UPDATE vdeploy.operation_event SET event_hash=%s WHERE op_id=%s",("a"*64,a.op))
            require(admin.rowcount==1,"TAMPER_SINGLE_ROW")
            admin.execute("ALTER TABLE vdeploy.operation_event ENABLE TRIGGER USER")
        require(reconcile(external,a)==UNKNOWN,"TAMPER_ACCEPTED")
        require(counts()==(1,1,0,1,1),"TAMPER_COUNTS")
        reject(lambda:query("vdeploy_admit",ADMIT,a.admit_args()),psycopg2.Error,"R3C_ADMISSION_HOLD")
        marker("PRIVILEGED_RECEIPT_HASH_CORRUPTION_DETECTED")
    elif scenario=="composite_fk":
        # Bypass only user triggers in disposable superuser transaction;
        # the actual cross-binding FK must be the rejecting constraint.
        try:
            with connection("postgres") as admin:
                admin.execute("ALTER TABLE vdeploy.operation DISABLE TRIGGER USER")
                admin.execute("UPDATE vdeploy.operation SET sha=%s WHERE op_id=%s",("e"*40,a.op))
        except psycopg2.errors.ForeignKeyViolation as exc:
            require(bool(exc.diag.constraint_name),"FK_NAME_MISSING")
            print("R3DR1_COMPOSITE_FK="+exc.diag.constraint_name,flush=True)
        else:
            raise AssertionError("COMPOSITE_FK_SUBSTITUTION_ACCEPTED")
        require(reconcile(external,a)==before,"FK_REJECTION_CHANGED_RECEIPT")
        marker("COMPOSITE_FK_SUBSTITUTION_REJECTED")
    else:
        raise AssertionError("UNKNOWN_ADVERSARIAL_SCENARIO")


def freshness(root):
    loc=root/"witness"
    loc.mkdir()
    external=anchor.LabAnchor.bootstrap(loc)
    with connection("vdeploy_admit") as cur,connection("postgres") as holder:
        bridge=AttemptBridge(external,str(uuid.uuid4()),xid(cur))
        observed=context()[2]-timedelta(seconds=54)
        pair=observation.pair(observed,bridge.state,AUTH)
        a=bridge.register_attempt(pair)
        # Test-only bounded timeout long enough to cross the 60s evidence gate.
        cur.execute("SET LOCAL lock_timeout='8s'")
        holder.execute("SELECT service_key FROM vdeploy.service WHERE service_key='image-worker' FOR UPDATE")
        q=Queue()
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(do_tx,cur,ADMIT,a.admit_args(),q)
            try:
                block_observed(pid(holder),q.get(timeout=3))
                deadline=time.monotonic()+7
                while context()[2]<=observed+timedelta(seconds=60):
                    require(time.monotonic()<deadline and not f.done(),"FRESHNESS_WAIT_BOUND")
                    time.sleep(.025)
                require(not f.done(),"ADMISSION_FINISHED_BEFORE_EXPIRY")
                holder.connection.commit()
                result=f.result(timeout=10)
            finally:
                holder.connection.rollback()
        require(result[0]=="P0001" and "R3C_ADMISSION_HOLD" in result[1],"STALE_LOCK_WAIT_NOT_REJECTED")
        require(reconcile(external,a)[0]=="NOT_COMMITTED" and counts()==(1,0,0,0,0),"FRESHNESS_MUTATION")
        marker("OBSERVED_LOCK_WAIT_CROSSED_EVIDENCE_EXPIRY")


def main():
    guard()
    action,scenario,root=sys.argv[1:]
    root=Path(root)
    require(root==Path("/state") and root.is_dir() and not root.is_symlink(),"DISPOSABLE_STATE_MOUNT")
    egress()
    if action=="prepare":
        prepare(scenario,root)
    elif action=="recover":
        recover(scenario,root)
    elif action=="test":
        if scenario=="freshness_lock":
            freshness(root)
        else:
            adversarial(scenario,root)
    else:
        raise AssertionError("UNKNOWN_ACTION")
    print("R3DR1_SYNTHETIC_SCENARIO_PASS_LIVE_HOLD",flush=True)


if __name__=="__main__":
    main()
