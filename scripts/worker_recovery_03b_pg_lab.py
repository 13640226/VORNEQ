"""03B: authenticate synthetic observations, then use real disposable PG18.7
witness/receipt transactions and the existing signed external anchor.

Two PostgreSQL system identifiers are distinct; all resources are on the same
GitHub runner. This does not establish operational authority independence.
No live endpoint, deployment, provider, or production credential is used.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import timedelta
from threading import Barrier

from config.tests import test_worker_recovery_03a_native_lab as prior
from config.tests import test_worker_release_governance as fixtures
from scripts import worker_cutover_attestation as attest
from scripts import worker_external_anchor_lab as anchor
from scripts import worker_hosted_policy as hosted
from scripts import worker_hosted_receipt_lab as pg
from scripts import worker_release_governance as gov

FROZEN = ("frozen", None, None, None, None)
SUCCESS = "LAB_EXTERNAL_ANCHOR_COMPLETE_LIVE_HOLD"


def read_disposable_state():
    anchor.guard()
    pg.guard()
    if not __debug__:
        raise gov.Hold("03B_ASSERTIONS_DISABLED")
    ids = pg.cluster_ids()
    times = []
    for host in ("receipts", "witness"):
        with pg.connection(host, pg.ROLES[host][2]) as cur:
            cur.execute("SELECT clock_timestamp(),current_setting('server_version_num'),"
                        "current_setting('fsync'),current_setting('synchronous_commit'),"
                        "current_setting('full_page_writes')")
            now, version, fsync, sync, pages = cur.fetchone()
            if (version, fsync, sync, pages) != ("180007", "on", "on", "on"):
                raise gov.Hold("03B_DURABILITY_OR_VERSION")
            times.append(now)
        if pg.snapshot(host) != FROZEN:
            raise gov.Hold("03B_SLOT_NOT_FROZEN")
    if abs(times[0]-times[1]) > timedelta(seconds=5):
        raise gov.Hold("03B_CLOCK_DRIFT")
    state = prior.digest({"domain": "03B-DISPOSABLE-PG18.7",
                          "cluster_ids": list(ids), "state": list(FROZEN)})
    return max(times), state


def pair(now, state, auth=pg.AUTH, *, e_change=None, r_change=None, x_change=None, comment_id=None):
    e = replace(fixtures.evidence(), observed_at=fixtures.iso(now),
                barrier_id="barrier-"+state, **(e_change or {}))
    r = hosted.RuntimeObservation(
        workspace=hosted.WORKSPACE, worker_service=e.service, web_service=e.web_service,
        old_deployment=e.old_deployment, old_sha=e.old_sha, target_sha=e.sha,
        web_sha=e.web_sha, barrier_id=e.barrier_id, epoch=1,
        observed_at=fixtures.iso(now), auto_deploy_off=True,
        platform_restart_barrier=True, inventory_complete=True, old_processes=0,
        legacy_consumers=0, active_jobs=0, unresolved_reservations=0, gates_closed=True,
        backup_verified=True, schema_verified=True, receipt_resource=hosted.RECEIPT_SERVICE,
        receipt_database=hosted.RECEIPT_DB, receipt_acl_verified=True,
        independent_witness_verified=True)
    r = replace(r, **(r_change or {}))
    s = dict(epoch=1, nonce="sup-"+state, evidence=asdict(e), runtime=asdict(r))
    c = fixtures.comment(e, auth, (1 if auth == pg.AUTH else 2) if comment_id is None else comment_id)
    c.update(created_at=fixtures.iso(now), updated_at=fixtures.iso(now))
    x = dict(epoch=1, nonce="gh-"+state, observed_at=fixtures.iso(now),
             evidence_digest=e.digest(), runtime_digest=prior.digest(s["runtime"]),
             auth_id=auth, actor=gov.OWNER, triggering_actor=gov.OWNER,
             main_sha=e.sha, sha=e.sha, comments=[c],
             checks=[dict(name=n, head_sha=e.sha, status="completed", conclusion="success")
                     for n in sorted(prior.CHECKS)])
    x.update(x_change or {})
    return (attest.seal_lab(prior.KEY_SUP, attest.SUPERVISOR, "cutover", s),
            attest.seal_lab(prior.KEY_GH, attest.GITHUB, "github", x))


def validate(trust, pair_value, auth):
    now, state = read_disposable_state()
    s, x = pair_value
    binding, cid = prior.qualify_observers(trust, s, x, now, auth)
    decoded_s = trust.open(s, attest.SUPERVISOR, "cutover")
    decoded_x = trust.open(x, attest.GITHUB, "github")
    if (decoded_s["evidence"]["barrier_id"] != "barrier-"+state
            or decoded_s["nonce"] != "sup-"+state or decoded_x["nonce"] != "gh-"+state):
        raise gov.Hold("03B_PG_OBSERVATION_BINDING")
    # Bind the actual disposable cluster identities and slot state in addition
    # to the signed observation bodies and owner-comment ID.
    result = (binding[0], binding[1], binding[2],
              prior.digest({"observation": binding[3], "pg_state": state, "comment_id": cid}))
    hosted.validate_witness_binding(*result)
    return result


def run(external):
    trust = attest.LabTrust(prior.KEY_SUP, prior.KEY_GH)
    now, state = read_disposable_state()
    def unchanged():
        assert external.current()[0] == 0
        assert pg.snapshot("receipts") == pg.snapshot("witness") == FROZEN
    good = pair(now, state)
    s, x = good
    checks = [dict(name=n, head_sha=pg.SHA, status="completed", conclusion="success")
              for n in sorted(prior.CHECKS)]
    invalid = (
        ("SIGNATURE_TAMPER", (replace(s, mac="0"*64), x)),
        ("WRONG_ISSUER", (x,s)),
        ("WRONG_PG_STATE_BINDING", pair(now, "0"*64)),
        ("WRONG_TARGET_SHA", pair(now,state,x_change={"main_sha":"c"*40})),
        ("STALE_OBSERVATION", pair(now-timedelta(seconds=61),state)),
        ("MISSING_CHECK", pair(now,state,x_change={"checks":checks[:-1]})),
        ("OPEN_GATE", pair(now,state,r_change={"gates_closed":False})),
        ("ACTIVE_WORK", pair(now,state,r_change={"active_jobs":1})),
        ("UNKNOWN_PAID_WORK", pair(now,state,e_change={"unknown_paid_jobs":1})),
        ("UNRESOLVED_RESERVATION", pair(now,state,r_change={"unresolved_reservations":1})),
        ("UNVERIFIED_WITNESS", pair(now,state,r_change={"independent_witness_verified":False})),
        ("WRONG_OWNER", pair(now,state,x_change={"actor":"other"})),
        ("WRONG_RUNTIME_DIGEST", pair(now,state,x_change={"runtime_digest":"0"*64})),
    )
    for name, value in invalid:
        try:
            validate(trust,value,pg.AUTH)
        except gov.Hold:
            unchanged()
            print("03B_NEGATIVE_PASS="+name,flush=True)
        else:
            raise AssertionError("invalid observation accepted: "+name)
    # Two distinct authenticated grants compete for the existing external
    # anchor and the two restricted PostgreSQL singleton slots.
    sync = Barrier(2,timeout=30)
    def attempt(auth):
        now,state=read_disposable_state()
        binding=validate(trust,pair(now,state,auth),auth)
        sync.wait()
        try:
            return anchor.candidate(external,binding,pg.consume,pg.snapshot)
        except gov.Hold:
            return "HOLD"
    with ThreadPoolExecutor(max_workers=2) as pool:
        result=list(pool.map(attempt,(pg.AUTH,"C3-LAB-OTHER-001")))
    assert sorted(result)==["HOLD",SUCCESS], result
    seq,_,binding=external.current()
    assert seq==2
    assert pg.snapshot("receipts")==pg.snapshot("witness")==("consumed",*binding)
    print("03B_REAL_PG_AUTHENTICATED_SINGLETON_PASS",flush=True)
    print("03B_DISTINCT_PG_SYSTEM_IDS_DURABILITY_PASS",flush=True)
    print("03B_SCOPE_SYNTHETIC_LAB_LIVE_RELEASE_HOLD",flush=True)
    return binding
