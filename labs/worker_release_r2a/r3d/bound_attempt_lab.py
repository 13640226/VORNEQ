"""R3-D: native deterministic lock races and transaction-bound recovery LAB.

No live adapter; all credentials/observations and witness are synthetic.
Outcome inspection is read-only and never authorizes or retries an operation.
"""
import ipaddress
import multiprocessing as mp
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from queue import Queue
from unittest.mock import patch

import psycopg2

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "r3c"))
from authenticated_admission_lab import (AUTH, Bridge, anchor, context, counts,
    denied, gov, guard as r3c_guard, observation, prior, query, reject, require,
    revocation, connection)
from apps.ai_ledger.call_authorization import authorized_paid_call, UnauthorizedPaidCall

MODE = "R3D_DISPOSABLE_ONLY"
ADMIT = "SELECT vdeploy.admit_reserved_lab(%s,%s,%s,%s)"
REVOKE = "SELECT vdeploy.record_lab_revocation(%s,%s,%s,%s,%s)"
INTENT = "SELECT vdeploy.record_lab_intent(%s,%s,%s)"
REGISTER = "SELECT vdeploy.register_reserved_attempt_lab(" + ",".join(["%s"]*12) + ",%s::xid8)"
INSPECT = "SELECT * FROM vdeploy.inspect_attempt_lab(%s,%s,%s,%s,%s::xid8,%s,%s,%s,%s,%s,%s)"
UNKNOWN = ("UNKNOWN",None,None,None,None,None)


def guard():
    r3c_guard()
    require(os.getenv("VORNEQ_R3D_LAB")==MODE,"R3D_LAB_ONLY")


def marker(name):
    print("R3D_PASS="+name,flush=True)


def execute(cur,sql,args=()):
    cur.execute(sql,args)
    return cur.fetchone()[0]


def xid(cur):
    return execute(cur,"SELECT pg_current_xact_id()::text")


def pid(cur):
    return execute(cur,"SELECT pg_backend_pid()")


@dataclass(frozen=True)
class Attempt:
    auth: str
    op: str
    epoch: str
    system: int
    xid: str
    head: str
    proof: str
    sha: str
    native: str
    governance: str
    comment: int

    def inspect_args(self):
        return (self.auth,self.op,self.epoch,self.system,self.xid,self.head,
                self.proof,self.sha,self.native,self.governance,self.comment)

    def admit_args(self):
        return self.auth,self.op,self.head,self.proof

    def witness_binding(self):
        return self.auth,self.sha,1,self.proof


class AttemptBridge(Bridge):
    def __init__(self,external,op,attempt_xid,auth=AUTH):
        guard()
        super().__init__(external,op,auth=auth)
        self.attempt_xid=attempt_xid
        self.state=prior.digest({"domain":"R3D-NATIVE-XID8","r3c_context":self.state,
                                 "attempt_xid":attempt_xid})

    def register_attempt(self,envelopes):
        binding,cid,body,e,native,issued,head=self.reserve_observation(envelopes)
        result=query("vdeploy_ingest",REGISTER,(self.auth,cid,self.op,self.epoch,self.system,
                     e.sha,body,e.digest(),gov.timestamp(e.observed_at),issued,
                     head,binding[3],self.attempt_xid))
        require(result==(native,),"ATTEMPT_REGISTRATION_DIGEST")
        return Attempt(self.auth,self.op,self.epoch,self.system,self.attempt_xid,head,
                       binding[3],e.sha,native,e.digest(),cid)


def register(external,attempt_xid,auth=AUTH,*,comment_id=None):
    bridge=AttemptBridge(external,str(uuid.uuid4()),attempt_xid,auth=auth)
    pair=observation.pair(context()[2],bridge.state,auth,comment_id=comment_id)
    return bridge,pair,bridge.register_attempt(pair)


def checkpoint(external,a):
    seq,head,binding=external.current()
    if seq not in (1,2) or binding!=a.witness_binding():
        raise gov.Hold("R3D_CHECKPOINT_BINDING")
    # Verify original reservation, including if completed checkpoint exists.
    rows,verified=anchor.read(external.anchor,external.pub)
    if verified!=(seq,head,binding) or len(rows)<2 or anchor.digest(rows[1][1],rows[1][2])!=a.head:
        raise gov.Hold("R3D_RESERVATION_HEAD")
    return seq,head,binding


def reconcile(external,a):
    guard()
    try:
        before=checkpoint(external,a)
        result=query("vdeploy_reader",INSPECT,a.inspect_args())
        if checkpoint(external,a)!=before or result is None:
            return UNKNOWN
        return result
    except (gov.Hold,psycopg2.Error,OSError,ValueError):
        return UNKNOWN


def await_outcome(external,a,expected,seconds=5):
    end=time.monotonic()+seconds
    result=reconcile(external,a)
    while result[0]=="IN_PROGRESS" and expected!="IN_PROGRESS" and time.monotonic()<end:
        time.sleep(.025)
        result=reconcile(external,a)
    require(result[0]==expected,"OUTCOME "+str(result))
    return result


def complete_verified(external,a):
    r=reconcile(external,a)
    require(r[:3]==("COMMITTED",1,1) and r[4:]==("ADMITTED",False),"COMPLETION_REQUIRES_EXACT_RECEIPT")
    external.complete(a.witness_binding())
    require(checkpoint(external,a)[0]==2,"CHECKPOINT_COMPLETE")


def block_observed(winner,loser,seconds=2.5):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if query("postgres","SELECT %s=ANY(pg_blocking_pids(%s))",(winner,loser))==(True,):
            return
        time.sleep(.015)
    raise AssertionError("EXPECTED_POSTGRES_LOCK_WAIT_NOT_OBSERVED")


def do_tx(cur,statement,args,ready):
    try:
        ready.put(pid(cur),timeout=2)
        value=execute(cur,statement,args)
        cur.connection.commit()
        return "OK",value
    except psycopg2.Error as exc:
        cur.connection.rollback()
        return exc.pgcode,str(exc)


def winner_then_loser(winner,loser,statement,args):
    ready=Queue(maxsize=1)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(do_tx,loser,statement,args,ready)
        try:
            lp=ready.get(timeout=3)
            block_observed(pid(winner),lp)
            require(not future.done(),"LOSER_FINISHED_BEFORE_RELEASE")
            winner.connection.commit()
            return future.result(timeout=12)
        finally:
            # Release on assertion/error, so no unbounded executor join.
            winner.connection.rollback()


def race(scenario,external):
    with connection("vdeploy_admit") as admission:
        bridge,pair,a=register(external,xid(admission))
        rev_args=bridge.validated_revocation(revocation(bridge))
        if scenario=="revoke_wins_admit":
            with connection("vdeploy_ingest") as rev:
                require(execute(rev,REVOKE,rev_args)=="REVOKED_BEFORE_ADMISSION","REVOCATION_RESULT")
                result=winner_then_loser(rev,admission,ADMIT,a.admit_args())
            require(result[0]=="P0001" and "R3C_ADMISSION_HOLD" in result[1],"ADMISSION_NOT_BLOCKED")
            require(reconcile(external,a)[0]=="NOT_COMMITTED" and counts()==(1,0,1,0,0),"REVOKE_FIRST_STATE")
            marker("OBSERVED_LOCK_REVOKE_WINS_ADMISSION")
            return
        if scenario=="admit_wins_revoke":
            require(execute(admission,ADMIT,a.admit_args())==1,"ADMIT")
            with connection("vdeploy_ingest") as rev:
                result=winner_then_loser(admission,rev,REVOKE,rev_args)
            require(result==("OK","RELEASED_NOT_SENT"),"ADMISSION_WIN_RESULT")
            r=reconcile(external,a)
            require(r[:3]==("COMMITTED",1,2) and r[4:]==("RELEASED_NOT_SENT",True),"ADMISSION_WIN_RECEIPT")
            require(counts()==(1,1,1,2,1) and checkpoint(external,a)[0]==1,"BURNED_CHECKPOINT")
            marker("OBSERVED_LOCK_ADMISSION_WINS_REVOCATION")
            return
        require(execute(admission,ADMIT,a.admit_args())==1,"ADMISSION")
        admission.connection.commit()
        complete_verified(external,a)
        # Re-authenticate the freshly observed synthetic revocation before locks.
        rev_args=bridge.validated_revocation(revocation(bridge))
        with connection("vdeploy_admit") as intent, connection("vdeploy_ingest") as rev:
            if scenario=="revoke_wins_intent":
                require(execute(rev,REVOKE,rev_args)=="RELEASED_NOT_SENT","REV_FIRST")
                result=winner_then_loser(rev,intent,INTENT,(AUTH,a.op,1))
                require(result[0]=="P0001" and "R3C_INTENT_HOLD" in result[1],"INTENT_NOT_BLOCKED")
                expect=(2,"RELEASED_NOT_SENT")
            elif scenario=="intent_wins_revoke":
                require(execute(intent,INTENT,(AUTH,a.op,1))=="LAB_SEND_INTENT_ONLY","INTENT_FIRST")
                result=winner_then_loser(intent,rev,REVOKE,rev_args)
                require(result==("OK","RECONCILIATION_REQUIRED"),"REV_AFTER_INTENT")
                expect=(3,"RECONCILIATION_REQUIRED")
            else:
                raise AssertionError("UNKNOWN_RACE")
        r=reconcile(external,a)
        require(r[:3]==("COMMITTED",1,expect[0]) and r[4:]==(expect[1],True),"INTENT_RACE_RECEIPT")
        require(counts()==(1,1,1,expect[0],1),"INTENT_RACE_COUNTS")
        marker("OBSERVED_LOCK_"+scenario.upper())


class CommitAckProxy:
    """Loopback-only protocol fault fixture; drops actual server COMMIT response."""
    def __init__(self):
        guard()
        self.listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        self.listener.bind(("127.0.0.1",0))
        self.listener.listen(1)
        self.listener.settimeout(12)
        self.port=self.listener.getsockname()[1]
        self.arm=threading.Event()
        self.dropped=threading.Event()
        self.errors=Queue()
        self.thread=threading.Thread(target=self.serve,daemon=True)

    @staticmethod
    def receive(sock,n):
        data=bytearray()
        while len(data)<n:
            chunk=sock.recv(n-len(data))
            if not chunk:
                raise EOFError("backend EOF")
            data.extend(chunk)
        return bytes(data)

    def serve(self):
        try:
            with closing(self.listener):
                client,_=self.listener.accept()
                with closing(client):
                    addresses={x[4][0] for x in socket.getaddrinfo("r3b-db",5432,socket.AF_INET)}
                    require(len(addresses)==1,"PROXY_DB_ADDRESS")
                    addr=ipaddress.ip_address(next(iter(addresses)))
                    require(addr.is_private and not addr.is_loopback and not addr.is_link_local,"PROXY_DB_NOT_PRIVATE")
                    with closing(socket.create_connection((str(addr),5432),timeout=6)) as server:
                        server.settimeout(12)
                        client.settimeout(12)
                        def upstream():
                            try:
                                while True:
                                    data=client.recv(65536)
                                    if not data:
                                        return
                                    server.sendall(data)
                            except OSError:
                                return
                        t=threading.Thread(target=upstream,daemon=True)
                        t.start()
                        try:
                            while True:
                                header=self.receive(server,5)
                                size=struct.unpack("!I",header[1:])[0]
                                require(4<=size<=4*1024*1024,"PROTOCOL_FRAME_SIZE")
                                payload=self.receive(server,size-4)
                                if self.arm.is_set() and header[:1]==b"C" and payload==b"COMMIT\x00":
                                    self.dropped.set()
                                    # No byte of the COMMIT CommandComplete reaches libpq.
                                    client.shutdown(socket.SHUT_RDWR)
                                    return
                                client.sendall(header+payload)
                        finally:
                            for sock in (client,server):
                                try: sock.shutdown(socket.SHUT_RDWR)
                                except OSError: pass
                            t.join(timeout=3)
                            require(not t.is_alive(),"PROXY_THREAD_LEAK")
        except Exception as exc:
            self.errors.put(exc)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self,typ,value,tb):
        self.thread.join(timeout=15)
        require(not self.thread.is_alive(),"PROXY_TIMEOUT")
        if not self.errors.empty():
            raise self.errors.get()
        require(self.dropped.is_set(),"ACTUAL_COMMIT_ACK_NOT_DROPPED")


def lost_ack(external):
    with CommitAckProxy() as proxy:
        with closing(psycopg2.connect(host="127.0.0.1",port=proxy.port,dbname="lab",
                     user="vdeploy_admit",password="r3b-disposable-role",sslmode="disable",
                     gssencmode="disable",connect_timeout=5,
                     options="-c statement_timeout=10000 -c lock_timeout=5000 -c idle_in_transaction_session_timeout=15000")) as db:
            with db.cursor() as cur:
                cur.execute("SELECT current_database(),session_user,current_setting('server_version_num'),"
                            "current_setting('fsync'),current_setting('synchronous_commit'),current_setting('full_page_writes')")
                require(cur.fetchone()==("lab","vdeploy_admit","180007","on","on","on"),"PROXY_DB_IDENTITY")
                _,_,a=register(external,xid(cur))
                require(reconcile(external,a)[0]=="IN_PROGRESS","PRE_COMMIT_STATE")
                require(execute(cur,ADMIT,a.admit_args())==1,"ADMISSION")
                require(reconcile(external,a)[0]=="IN_PROGRESS","UNCOMMITTED_RECEIPT_VISIBILITY")
                marker("BOUND_XID_IN_PROGRESS")
                proxy.arm.set()
                reject(db.commit,psycopg2.Error)
                require(proxy.dropped.wait(timeout=3),"SERVER_ACK_NOT_OBSERVED")
    r=await_outcome(external,a,"COMMITTED")
    require(r[:3]==("COMMITTED",1,1) and r[4:]==("ADMITTED",False),"LOST_ACK_RECEIPT")
    require(checkpoint(external,a)[0]==1,"NO_AUTOMATIC_COMPLETION")
    reject(lambda:query("vdeploy_admit",ADMIT,a.admit_args()),psycopg2.Error,"R3C_ADMISSION_HOLD")
    marker("ACTUAL_COMMIT_ACK_DROPPED_COMMITTED_READBACK_NO_RETRY")


def child_attempt(pipe,after_commit):
    guard()
    with connection("vdeploy_admit") as cur:
        pipe.send(("XID",xid(cur)))
        require(pipe.poll(12),"CHILD_NO_RESERVATION")
        args=pipe.recv()
        require(execute(cur,ADMIT,args)==1,"CHILD_ADMISSION")
        if after_commit:
            cur.connection.commit()
            pipe.send("COMMIT_RETURNED")
        else:
            pipe.send("UNCOMMITTED")
        # Process killed before orchestration can complete checkpoint.
        require(pipe.poll(12),"EXPECTED_PROCESS_DEATH")


def process_death(external,after_commit):
    parent,child=mp.get_context("spawn").Pipe()
    proc=mp.get_context("spawn").Process(target=child_attempt,args=(child,after_commit))
    proc.start()
    child.close()
    try:
        require(parent.poll(8),"CHILD_XID_TIMEOUT")
        label,attempt_xid=parent.recv()
        require(label=="XID","CHILD_BINDING")
        _,_,a=register(external,attempt_xid)
        parent.send(a.admit_args())
        require(parent.poll(10),"CHILD_MUTATION_TIMEOUT")
        expected="COMMIT_RETURNED" if after_commit else "UNCOMMITTED"
        require(parent.recv()==expected,"CHILD_COMMIT_BOUNDARY")
        if not after_commit:
            require(reconcile(external,a)[0]=="IN_PROGRESS","CHILD_XID_IN_PROGRESS")
        proc.kill()
        proc.join(5)
        require(not proc.is_alive() and proc.exitcode==-9,"PROCESS_DEATH_NOT_OBSERVED")
        result=await_outcome(external,a,"COMMITTED" if after_commit else "NOT_COMMITTED")
        require(checkpoint(external,a)[0]==1,"CHECKPOINT_NOT_BURNED")
        require(counts()==((1,1,0,1,1) if after_commit else (1,0,0,0,0)),"PROCESS_DEATH_COUNTS")
        reject(lambda:query("vdeploy_admit",ADMIT,a.admit_args()),psycopg2.Error,"R3C_ADMISSION_HOLD")
        marker("EXECUTOR_KILLED_AFTER_COMMIT" if after_commit else "EXECUTOR_KILLED_BEFORE_COMMIT_PROVEN_ABORT")
    finally:
        parent.close()
        if proc.is_alive():
            proc.kill()
        proc.join(5)


def adversarial(external):
    with connection("vdeploy_admit") as cur:
        bridge,pair,a=register(external,xid(cur))
        require(reconcile(external,a)[0]=="IN_PROGRESS","BOUND_ACTIVE_XID")
        for change in ({"op":str(uuid.uuid4())},{"xid":str(int(a.xid)+1)},{"system":a.system+1},
                       {"epoch":str(uuid.uuid4())},{"head":"0"*64},{"proof":"0"*64},
                       {"sha":"0"*40},{"native":"0"*64},{"comment":a.comment+1},
                       {"governance":"0"*64},{"auth":"WRONG-AUTH"}):
            require(reconcile(external,replace(a,**change))==UNKNOWN,"SUBSTITUTED_ATTEMPT "+str(change))
        marker("EXACT_READBACK_BINDING_SUBSTITUTIONS")
        # Wrong xid cannot consume even with correct op and reservation proof.
        reject(lambda:query("vdeploy_admit",ADMIT,a.admit_args()),psycopg2.Error,"R3C_ADMISSION_HOLD")
        for role in ("vdeploy_admit","vdeploy_ingest","vdeploy_reconcile","vdeploy_reader","vdeploy_public_probe"):
            denied(role,"TRUNCATE vdeploy.operation_event")
            denied(role,"ALTER TABLE vdeploy.operation_event DISABLE TRIGGER ALL")
            denied(role,"SET ROLE vdeploy_owner")
            denied(role,"UPDATE vdeploy.authorization SET attempt_xid='1'::xid8")
            denied(role,"INSERT INTO vdeploy.operation_event DEFAULT VALUES")
            denied(role,"SELECT vdeploy.register_reserved_lab(NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL)")
            if role!="vdeploy_reader":
                denied(role,INSPECT,a.inspect_args())
            if role!="vdeploy_admit":
                denied(role,ADMIT,a.admit_args())
        marker("RUNTIME_ACL_MUTATION_LEGACY_AND_XID_REPLAY_DENIED")
        with patch.dict(os.environ,{"VORNEQ_R3D_LAB":""}):
            reject(guard,AssertionError,"R3D_LAB_ONLY")
        with patch.dict(os.environ,{"RENDER":"true"}):
            reject(guard,AssertionError,"HOSTED_OR_PROVIDER_CONFIG_REFUSED")
        def paid():
            with authorized_paid_call(a,kind="image"):
                raise AssertionError("DEPLOYMENT_GRANT_AUTHORIZED_PAID")
        reject(paid,UnauthorizedPaidCall)
        require(query("vdeploy_reader","SELECT * FROM vdeploy.r3d_lab_status")==("R3D_SYNTHETIC_ONLY",False,False),"LIVE_OR_PAID_GATE")
        marker("DEFAULT_OFF_HOSTED_REFUSAL_AND_DEPLOYMENT_NOT_FINANCIAL")
        # Commit issued xid WITHOUT operation: committed transaction is not admission.
        cur.connection.commit()
        require(reconcile(external,a)==UNKNOWN and counts()==(1,0,0,0,0),"COMMIT_WITHOUT_RECEIPT_MUST_BE_UNKNOWN")
        marker("COMMITTED_XID_WITHOUT_RECEIPT_UNKNOWN")


def lock_timeout(external):
    with connection("vdeploy_admit") as cur,connection("postgres") as holder:
        _,_,a=register(external,xid(cur))
        cur.execute("SET LOCAL lock_timeout='1800ms'")
        holder.execute("SELECT service_key FROM vdeploy.service WHERE service_key='image-worker' FOR UPDATE")
        q=Queue()
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(do_tx,cur,ADMIT,a.admit_args(),q)
            block_observed(pid(holder),q.get(timeout=3),seconds=1.3)
            result=f.result(timeout=5)
        require(result[0]=="55P03","LOCK_TIMEOUT_SQLSTATE")
        require(reconcile(external,a)[0]=="NOT_COMMITTED" and counts()==(1,0,0,0,0),"LOCK_TIMEOUT_MUTATION")
        marker("OBSERVED_LOCK_TIMEOUT_NO_MUTATION")


def deadlock(external):
    # Admin fixture deliberately violates lock order to create real deadlock.
    # Runtime routines still obey service -> authorization -> operation.
    with connection("vdeploy_admit") as cur,connection("postgres") as holder:
        _,_,a=register(external,xid(cur))
        holder.execute("SET LOCAL deadlock_timeout='100ms'")
        holder.execute("SELECT auth_id FROM vdeploy.authorization WHERE auth_id=%s FOR UPDATE",(AUTH,))
        q=Queue()
        with ThreadPoolExecutor(max_workers=1) as pool:
            f=pool.submit(do_tx,cur,ADMIT,a.admit_args(),q)
            try:
                block_observed(pid(holder),q.get(timeout=3))
                try:
                    holder.execute("SELECT service_key FROM vdeploy.service WHERE service_key='image-worker' FOR UPDATE")
                    admin_result="OK"
                    holder.connection.commit()
                except psycopg2.Error as exc:
                    admin_result=exc.pgcode
                    holder.connection.rollback()
                result=f.result(timeout=12)
            finally:
                holder.connection.rollback()
        require(sorted((admin_result,result[0]))==["40P01","OK"],"DEADLOCK_VICTIM_SQLSTATE")
        expected="COMMITTED" if result[0]=="OK" else "NOT_COMMITTED"
        require(reconcile(external,a)[0]==expected and checkpoint(external,a)[0]==1,"DEADLOCK_RECONCILIATION")
        require(counts()==((1,1,0,1,1) if expected=="COMMITTED" else (1,0,0,0,0)),"DEADLOCK_COUNTS")
        reject(lambda:query("vdeploy_admit",ADMIT,a.admit_args()),psycopg2.Error,"R3C_ADMISSION_HOLD")
        marker("REAL_DEADLOCK_40P01_ONE_VICTIM_NO_RETRY")


def disconnect_before_commit(external):
    a=None
    try:
        with connection("vdeploy_admit") as cur:
            _,_,a=register(external,xid(cur))
            backend=pid(cur)
            require(execute(cur,ADMIT,a.admit_args())==1,"DISCONNECT_ADMISSION")
            require(reconcile(external,a)[0]=="IN_PROGRESS","DISCONNECT_PRE_COMMIT")
            require(query("postgres","SELECT pg_terminate_backend(%s)",(backend,))==(True,),"TERMINATION_REFUSED")
            # Backend terminated; COMMIT cannot establish a successful outcome.
            cur.connection.commit()
            raise AssertionError("TERMINATED_CONNECTION_COMMITTED")
    except psycopg2.Error:
        require(a is not None,"DISCONNECT_BEFORE_REGISTRATION")
    require(await_outcome(external,a,"NOT_COMMITTED")[2]==0 and counts()==(1,0,0,0,0),"DISCONNECT_ROLLBACK")
    require(checkpoint(external,a)[0]==1,"DISCONNECT_BURN")
    reject(lambda:query("vdeploy_admit",ADMIT,a.admit_args()),psycopg2.Error,"R3C_ADMISSION_HOLD")
    marker("REAL_BACKEND_DISCONNECT_BEFORE_COMMIT_PROVEN_ABORT")



def p0_a01(external, positive):
    # Separate hosted jobs provide fresh databases for each control.
    second_auth = "C3-LAB-002"
    require(counts()==(0,0,0,0,0),"P0_FRESH_DB")
    if positive:
        with connection("vdeploy_admit") as cur:
            _,_,b=register(external,xid(cur),auth=second_auth,comment_id=102)
            require(execute(cur,ADMIT,b.admit_args())==1,"P0_POSITIVE_ADMISSION")
        require(reconcile(external,b)[:3]==("COMMITTED",1,1),"P0_POSITIVE_RECEIPT")
        require(counts()==(1,1,0,1,1),"P0_POSITIVE_COUNTS")
        marker("P0_A01_POSITIVE_CONTROL")
        return
    with connection("vdeploy_admit") as cur:
        _,_,a=register(external,xid(cur),comment_id=101)
        require(execute(cur,ADMIT,a.admit_args())==1,"P0_FIRST_ADMISSION")
    before=reconcile(external,a)
    require(before[:3]==("COMMITTED",1,1) and before[4:]==("ADMITTED",False),"P0_FIRST_RECEIPT")
    with tempfile.TemporaryDirectory() as root:
        second=anchor.LabAnchor.bootstrap(Path(root))
        with connection("vdeploy_admit") as cur:
            _,_,b=register(second,xid(cur),auth=second_auth,comment_id=102)
            require(a.auth!=b.auth and a.op!=b.op and a.xid!=b.xid and a.comment!=b.comment,
                    "P0_DISTINCT_IDENTITIES")
            require(counts()==(2,1,0,1,1),"P0_SECOND_REGISTERED")
            try:
                execute(cur,ADMIT,b.admit_args())
            except psycopg2.Error as exc:
                require(exc.pgcode=="P0001" and "R3C_ADMISSION_HOLD" in str(exc),"P0_WRONG_DENIAL")
                cur.connection.rollback()
            else:
                raise AssertionError("P0_BARRIER_TAKEOVER")
        require(counts()==(2,1,0,1,1),"P0_GENERATION_OR_EVENT_MUTATION")
        require(reconcile(external,a)==before,"P0_FIRST_RECEIPT_CHANGED")
        require(checkpoint(second,b)[0]==1,"P0_SECOND_WITNESS_CHANGED")
        marker("P0_A01_UNRESOLVED_BARRIER_DENIAL")


def main():
    guard()
    scenario=sys.argv[1]
    for host in ("pypi.org","github.com","1.1.1.1"):
        try:
            socket.create_connection((host,443),timeout=3).close()
        except OSError:
            continue
        raise AssertionError("EXTERNAL_EGRESS")
    marker("NEGATIVE_EGRESS")
    with tempfile.TemporaryDirectory() as root:
        external=anchor.LabAnchor.bootstrap(Path(root))
        if scenario in ("revoke_wins_admit","admit_wins_revoke","revoke_wins_intent","intent_wins_revoke"):
            race(scenario,external)
        elif scenario in ("p0_a01_positive","p0_a01_barrier"):
            p0_a01(external,scenario=="p0_a01_positive")
        elif scenario=="lost_ack":
            lost_ack(external)
        elif scenario=="death_before_commit":
            process_death(external,False)
        elif scenario=="death_after_commit":
            process_death(external,True)
        elif scenario=="adversarial":
            adversarial(external)
        elif scenario=="lock_timeout":
            lock_timeout(external)
        elif scenario=="deadlock":
            deadlock(external)
        elif scenario=="disconnect_before_commit":
            disconnect_before_commit(external)
        else:
            raise AssertionError("UNKNOWN_SCENARIO")
    print("R3D_SYNTHETIC_SCENARIO_PASS_LIVE_HOLD",flush=True)


if __name__=="__main__":
    main()
