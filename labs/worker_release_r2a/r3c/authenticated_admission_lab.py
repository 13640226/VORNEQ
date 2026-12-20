"""R3-C disposable integration of existing governance, witness and vdeploy.

This is not a production observer, trusted endpoint, or deploy adapter.
All signed observations are synthetic. Restricted DB roles share no DML.
"""
import hashlib
import os
import socket
import sys
import tempfile
import uuid
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import psycopg2

from config.tests import test_worker_recovery_03a_native_lab as prior
from config.tests import test_worker_release_governance as fixtures
from scripts import worker_recovery_03b_pg_lab as observation
from scripts import worker_external_anchor_lab as anchor
from scripts import worker_cutover_attestation as attest
from scripts import worker_release_governance as gov

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r3b"))
from test_native_schema import connection, denied, guard as db_guard, require

MODE = "R3C_DISPOSABLE_ONLY"
AUTH = fixtures.AUTH


def guard():
    db_guard()
    anchor.guard()
    require(os.getenv("VORNEQ_R3C_LAB") == MODE, "R3C_LAB_ONLY")


def query(role, statement, params=()):
    guard()
    with connection(role) as cur:
        cur.execute(statement, params)
        row = cur.fetchone()
    # Return only after context manager committed; do not retry exceptions.
    return row


def context():
    return query("vdeploy_reader", "SELECT * FROM vdeploy.lab_context()")


def reject(call, exc_type, marker=None):
    try:
        call()
    except exc_type as exc:
        require(marker is None or marker in str(exc), "WRONG_HOLD: " + str(exc))
    else:
        raise AssertionError("EXPECTED_HOLD")


class Bridge:
    def __init__(self, external, op, auth=AUTH):
        guard()
        self.auth = auth
        self.external = external
        self.op = op
        self.epoch, self.system, _ = context()
        self.state = prior.digest({"domain": "R3C-LAB-PG18.7", "epoch_uuid": self.epoch,
                                   "system_id": self.system, "op": op, "service": "image-worker",
                                   "environment": "lab"})
        self.trust = attest.LabTrust(prior.KEY_SUP, prior.KEY_GH)

    def validate(self, envelopes):
        ep, system, now = context()
        require((ep, system) == (self.epoch, self.system), "AUTHORITY_CHANGED")
        return self._validate_at(envelopes, now)

    def _validate_at(self, envelopes, now):
        """Pure proof reconstruction; admission still requires live DB-clock validation."""
        s, x = envelopes
        base, cid = prior.qualify_observers(self.trust, s, x, now, self.auth)
        sb = self.trust.open(s, attest.SUPERVISOR, "cutover")
        xb = self.trust.open(x, attest.GITHUB, "github")
        if (sb["evidence"]["barrier_id"] != "barrier-" + self.state or
                sb["nonce"] != "sup-" + self.state or xb["nonce"] != "gh-" + self.state):
            raise gov.Hold("R3C_NATIVE_OBSERVATION_BINDING")
        e = gov.Evidence(**sb["evidence"])
        body = attest.canonical(sb["evidence"]).decode("ascii")
        native = hashlib.sha256(("vorneq.deploy.evidence.v1|" + body).encode("ascii")).hexdigest()
        proof = prior.digest({"domain": "R3C-WITNESS-FIRST", "observation": base[3],
                              "native_context": self.state, "comment_id": cid,
                              "native_digest": native, "governance_digest": e.digest()})
        issued = gov.timestamp(next(c["created_at"] for c in xb["comments"] if c["id"] == cid))
        return (self.auth, e.sha, 1, proof), cid, body, e, native, issued

    def reserve_observation(self, envelopes, after_witness=None):
        binding, cid, body, e, native, issued = self.validate(envelopes)
        if self.external.current()[0] != 0:
            raise gov.Hold("R3C_SLOT_NOT_FRESH")
        # Commit external offline witness first, then compare-and-append anchor.
        self.external.reserve(binding, after_witness=after_witness)
        seq, head, actual = self.external.current()
        if seq != 1 or actual != binding:
            raise gov.Hold("R3C_RESERVATION_HOLD")
        # Revalidate signed data again after the external write, no new ID.
        require(self.validate(envelopes)[0] == binding, "OBSERVATION_CHANGED")
        return binding, cid, body, e, native, issued, head

    def register(self, envelopes, after_witness=None):
        binding, cid, body, e, native, issued, head = self.reserve_observation(envelopes, after_witness)
        result = query("vdeploy_ingest", "SELECT vdeploy.register_reserved_lab("
                       "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                       (self.auth,cid,self.op,self.epoch,self.system,e.sha,body,e.digest(),
                        gov.timestamp(e.observed_at),issued,head,binding[3]))
        require(result == (native,), "NATIVE_DIGEST_MISMATCH")
        return binding, head

    def readback(self, envelopes, generation, events, reservation_head):
        binding, cid, _, e, native, _ = self.validate(envelopes)
        reservation = query("vdeploy_reader", "SELECT * FROM vdeploy.inspect_lab_reservation(%s,%s)",
                            (self.auth,self.op))
        require(reservation == (reservation_head,binding[3],cid), "RESERVATION_READBACK")
        result = query("vdeploy_reader", "SELECT * FROM vdeploy.inspect_lab_receipt("
                       "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                       (self.op,self.auth,self.epoch,"image-worker","lab",e.sha,native,
                        e.digest(),generation,self.system))
        require(result[0:2] == ("LAB_SCHEMA_RECEIPT_MATCH",events)
                and gov.DIGEST.fullmatch(result[2]), "NATIVE_RECEIPT_HOLD")
        return result[2]

    def admit(self, envelopes):
        binding = self.validate(envelopes)[0]
        seq, head, actual = self.external.current()
        if seq != 1 or actual != binding:
            raise gov.Hold("R3C_NO_CURRENT_RESERVATION")
        # No retry on loss of commit acknowledgement. R3-D owns reconciliation.
        generation, = query("vdeploy_admit", "SELECT vdeploy.admit_reserved_lab(%s,%s,%s,%s)",
                             (self.auth,self.op,head,binding[3]))
        self.readback(envelopes,generation,1,head)
        self.external.complete(binding)
        seq, _, actual = self.external.current()
        require(seq == 2 and actual == binding, "CHECKPOINT_READBACK")
        return generation, head

    def intent(self, envelopes, generation):
        binding = self.validate(envelopes)[0]
        seq, _, actual = self.external.current()
        if seq != 2 or actual != binding:
            raise gov.Hold("R3C_INTENT_CHECKPOINT_HOLD")
        return query("vdeploy_admit", "SELECT vdeploy.record_lab_intent(%s,%s,%s)",
                     (self.auth,self.op,generation))[0]

    def validated_revocation(self, envelope):
        ep, system, now = context()
        if (ep,system) != (self.epoch,self.system):
            raise gov.Hold("R3C_REVOCATION_AUTHORITY_HOLD")
        x = self.trust.open(envelope,attest.GITHUB,"github")
        if set(x) != {"domain","state","auth_id","observed_at","comment"} or (
                x["domain"],x["state"],x["auth_id"]) != ("R3C-REVOCATION",self.state,self.auth):
            raise gov.Hold("R3C_REVOCATION_BINDING")
        c = x["comment"]
        if not isinstance(c,dict) or not isinstance(c.get("user"),dict):
            raise gov.Hold("R3C_REVOCATION_IDENTITY")
        match = gov.REVOKE.fullmatch(c.get("body","")) if isinstance(c.get("body"),str) else None
        if (c["user"].get("login") != gov.OWNER or c["user"].get("type") != "User"
                or c.get("author_association") != "OWNER" or type(c.get("id")) is not int
                or c["id"]<=0 or not match or match["auth"]!=self.auth):
            raise gov.Hold("R3C_REVOCATION_IDENTITY")
        observed, issued = gov.timestamp(x["observed_at"]),gov.timestamp(c.get("created_at"))
        if not timedelta(0)<=now-observed<=timedelta(seconds=60) or issued>now:
            raise gov.Hold("R3C_REVOCATION_FRESHNESS")
        digest = hashlib.sha256(envelope.body).hexdigest()
        return self.auth,c["id"],issued,observed,digest

    def revoke(self, envelope):
        return query("vdeploy_ingest", "SELECT vdeploy.record_lab_revocation(%s,%s,%s,%s,%s)",
                     self.validated_revocation(envelope))[0]


def revocation(bridge, actor=gov.OWNER):
    now = fixtures.iso(context()[2])
    return attest.seal_lab(prior.KEY_GH,attest.GITHUB,"github",
                           {"domain":"R3C-REVOCATION","state":bridge.state,"auth_id":bridge.auth,
                            "observed_at":now,"comment":{"id":99,"user":{"login":actor,"type":"User"},
                            "author_association":"OWNER","created_at":now,
                            "body":"OWNER-AUTH-WORKER-REVOKE "+bridge.auth}})


def counts():
    return query("postgres", "SELECT (SELECT count(*) FROM vdeploy.authorization),"
                 "(SELECT count(*) FROM vdeploy.operation),(SELECT count(*) FROM vdeploy.revocation),"
                 "(SELECT count(*) FROM vdeploy.operation_event),(SELECT last_generation FROM vdeploy.generation_counter)")


def run(scenario, external):
    bridge = Bridge(external,str(uuid.uuid4()))
    now = context()[2]
    pair = observation.pair(now,bridge.state,AUTH)
    s,x = pair
    for name,bad in (
        ("FORGED_SIGNATURE",(replace(s,mac="0"*64),x)),
        ("WRONG_OBSERVER",(x,s)),
        ("WRONG_NATIVE_CONTEXT",observation.pair(now,"0"*64,AUTH)),
        ("WRONG_OWNER",observation.pair(now,bridge.state,AUTH,x_change={"actor":"other"})),
        ("STALE",observation.pair(now-timedelta(seconds=61),bridge.state,AUTH)),
        ("FUTURE",observation.pair(now+timedelta(seconds=10),bridge.state,AUTH)),
        ("UNKNOWN_PAID_WORK",observation.pair(now,bridge.state,AUTH,e_change={"unknown_paid_jobs":1})),
    ):
        reject(lambda:bridge.register(bad),gov.Hold)
        require(external.current()[0]==0 and counts()==(0,0,0,0,0),"PREVALIDATION_MUTATION")
        print("R3C_PASS="+name,flush=True)
    require(query("vdeploy_reader","SELECT * FROM vdeploy.r3c_lab_status")
            ==("R3C_SYNTHETIC_ONLY",False,False),"LIVE_OR_PAID_GATE")
    for role in ("vdeploy_admit","vdeploy_ingest","vdeploy_reader","vdeploy_reconcile","vdeploy_public_probe"):
        denied(role,"SELECT vdeploy.admit(%s,%s)",(bridge.op,AUTH))
        denied(role,"TRUNCATE vdeploy.operation_event")
        denied(role,"INSERT INTO vdeploy.revocation(auth_id,owner_comment_id,issued_at) VALUES('fake',1,now())")
        denied(role,"SET ROLE vdeploy_owner")
        if role!="vdeploy_admit":
            denied(role,"SELECT vdeploy.admit_reserved_lab(%s,%s,%s,%s)",(AUTH,bridge.op,"a"*64,"b"*64))
        if role!="vdeploy_ingest":
            denied(role,"SELECT vdeploy.record_lab_revocation(%s,99,now(),now(),%s)",(AUTH,"a"*64))
    print("R3C_PASS=RESTRICTED_ROLE_AND_LEGACY_DENIAL",flush=True)
    if scenario=="witness_interruption":
        def interruption():
            raise gov.Hold("INJECTED_AFTER_WITNESS_COMMIT")
        reject(lambda:bridge.register(pair,interruption),gov.Hold,"INJECTED_AFTER_WITNESS_COMMIT")
        require(counts()==(0,0,0,0,0),"PG_WRITE_BEFORE_WITNESS")
        reject(external.current,gov.Hold,"ANCHOR_OFFLINE_DIVERGENCE")
        reject(lambda:bridge.register(pair),gov.Hold,"ANCHOR_OFFLINE_DIVERGENCE")
        require(counts()==(0,0,0,0,0),"BURNED_SLOT_REPLAY")
        print("R3C_PASS=WITNESS_FIRST_INTERRUPTION_NO_PG_WRITE_NO_RETRY",flush=True)
        return
    binding,head = bridge.register(pair)
    require(counts()==(1,0,0,0,0),"REGISTERED_SLOT")
    reject(lambda:bridge.register(pair),gov.Hold,"R3C_SLOT_NOT_FRESH")
    # Wrong signed revocation cannot reach the database.
    reject(lambda:bridge.revoke(revocation(bridge,"other")),gov.Hold)
    require(counts()==(1,0,0,0,0),"FORGED_REVOCATION_MUTATION")
    reject(lambda:query("vdeploy_admit","SELECT vdeploy.admit_reserved_lab(%s,%s,%s,%s)",
                        (AUTH,str(uuid.uuid4()),head,binding[3])),psycopg2.Error,"R3C_ADMISSION_HOLD")
    if scenario=="revoked_before_admission":
        require(bridge.revoke(revocation(bridge))=="REVOKED_BEFORE_ADMISSION","REVOCATION_RESULT")
        reject(lambda:bridge.admit(pair),psycopg2.Error,"R3C_ADMISSION_HOLD")
        require(counts()==(1,0,1,0,0) and external.current()[0]==1,"REVOCATION_ATOMICITY")
        print("R3C_PASS=REVOCATION_BEFORE_ADMISSION_BURNS_SLOT",flush=True)
        return
    generation, stored_head = bridge.admit(pair)
    require((generation,stored_head)==(1,head) and counts()==(1,1,0,1,1),"ATOMIC_ADMISSION")
    reject(lambda:bridge.admit(pair),gov.Hold,"R3C_NO_CURRENT_RESERVATION")
    reject(lambda:query("vdeploy_admit","SELECT vdeploy.admit_reserved_lab(%s,%s,%s,%s)",
                        (AUTH,bridge.op,head,binding[3])),psycopg2.Error,"R3C_ADMISSION_HOLD")
    reject(lambda:bridge.intent(pair,generation+1),psycopg2.Error,"R3C_INTENT_HOLD")
    print("R3C_PASS=ATOMIC_ADMISSION_RECEIPT_STABLE_ID_FENCING",flush=True)
    if scenario=="revoked_before_intent":
        require(bridge.revoke(revocation(bridge))=="RELEASED_NOT_SENT","REVOCATION_RESULT")
        reject(lambda:bridge.intent(pair,generation),psycopg2.Error,"R3C_INTENT_HOLD")
        events=2
    elif scenario=="revoked_after_intent":
        require(bridge.intent(pair,generation)=="LAB_SEND_INTENT_ONLY","SYNTHETIC_INTENT")
        require(bridge.revoke(revocation(bridge))=="RECONCILIATION_REQUIRED","REVOCATION_RESULT")
        reject(lambda:bridge.intent(pair,generation),psycopg2.Error,"R3C_INTENT_HOLD")
        events=3
    else:
        raise AssertionError("UNKNOWN_SCENARIO")
    bridge.readback(pair,generation,events,head)
    require(counts()==(1,1,1,events,1),"REVOCATION_RECEIPT_ATOMICITY")
    print("R3C_PASS="+scenario.upper()+"_RECEIPT_SEALED",flush=True)


if __name__=="__main__":
    guard()
    for host in ("pypi.org", "github.com", "1.1.1.1"):
        try:
            socket.create_connection((host,443),timeout=3).close()
        except OSError:
            continue
        raise AssertionError("EXTERNAL_EGRESS")
    print("R3C_PASS=NEGATIVE_EGRESS",flush=True)
    with tempfile.TemporaryDirectory() as root:
        run(sys.argv[1],anchor.LabAnchor.bootstrap(Path(root)))
    print("R3C_SYNTHETIC_SCENARIO_PASS_LIVE_HOLD",flush=True)
