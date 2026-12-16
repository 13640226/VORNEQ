"""Native tests for the R2-A-R1 prototype. Runs against a disposable LAB cluster.
Every test connects as the restricted role it exercises (never as superuser),
except fixture setup which acts as vdeploy_owner via SET ROLE."""
import sys, uuid, threading, time, datetime as dt, json
import psycopg2, psycopg2.errors

DSN = "host=127.0.0.1 port=55432 dbname=lab"
RESULTS = []

def conn(role, app=None, autocommit=True):
    c = psycopg2.connect(DSN + f" user={role}" + (f" application_name={app}" if app else ""))
    c.autocommit = autocommit
    return c

def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" -- {detail}" if detail else ""))

def expect_error(name, fn, needle):
    try:
        fn(); check(name, False, "no error raised")
    except psycopg2.Error as e:
        msg = (e.pgerror or str(e)).strip().splitlines()[0]
        check(name, needle in msg, msg)

def now(): return dt.datetime.now(dt.timezone.utc)
SHA = "a" * 40
SVC, ENV = "image-worker", "lab"

def seed():
    c = conn("postgres"); cur = c.cursor()
    cur.execute("SET ROLE vdeploy_owner")
    cur.execute("RESET ROLE"); cur.execute("SELECT system_identifier FROM pg_control_system()"); system_id = cur.fetchone()[0]; cur.execute("SET ROLE vdeploy_owner")
    cur.execute("INSERT INTO vdeploy.authority_epoch(epoch_id, db_system_identifier, reason) VALUES (%s, %s, 'lab initial epoch')", (str(uuid.uuid4()), system_id))
    cur.execute("INSERT INTO vdeploy.generation_counter(epoch_id,last_generation) SELECT epoch_id,0 FROM vdeploy.authority_epoch WHERE is_current")
    cur.execute("INSERT INTO vdeploy.service VALUES (%s,%s,'synthetic-srv-1'), ('other-worker','lab','synthetic-srv-2')", (SVC, ENV))
    c.close()

_comment = [1000]
def new_auth(service=SVC, observed_offset=0, issued_offset=0, ttl_min=30, ttl_sec=None):
    ing = conn("vdeploy_ingest"); cur = ing.cursor()
    payload = json.dumps({"service": service, "sha": SHA, "nonce": str(uuid.uuid4())}, sort_keys=True, separators=(",", ":"))
    cur.execute("SELECT vdeploy.ingest_evidence(%s,%s,%s,%s,%s)", (service, ENV, SHA, now() + dt.timedelta(seconds=observed_offset), payload))
    digest = cur.fetchone()[0]
    _comment[0] += 1
    auth = f"AUTH-{uuid.uuid4().hex[:12].upper()}"
    issued = now() + dt.timedelta(seconds=issued_offset)
    cur.execute("SELECT vdeploy.ingest_authorization(%s,%s,'13640226',%s,%s,%s,%s,%s,%s)",
                (auth, _comment[0], service, ENV, SHA, digest, issued, issued + (dt.timedelta(seconds=ttl_sec) if ttl_sec else dt.timedelta(minutes=ttl_min))))
    ing.close()
    return auth

def admit(auth, op=None):
    op = op or str(uuid.uuid4())
    c = conn("vdeploy_admit", app=f"vdeploy:{op}"); cur = c.cursor()
    cur.execute("SELECT * FROM vdeploy.admit(%s,%s)", (op, auth)); row = cur.fetchone(); c.close()
    return op, row

def transition(role, op, gen, frm, to, reason="lab", evd=None, dep=None):
    c = conn(role); cur = c.cursor()
    cur.execute("SELECT vdeploy.transition(%s,%s,%s,%s,%s,%s,%s)", (op, gen, frm, to, reason, evd, dep)); r = cur.fetchone()[0]; c.close(); return r

def release(op, gen):  # bring an ADMITTED op to terminal to free the barrier
    transition("vdeploy_admit", op, gen, "ADMITTED", "RELEASED_NOT_SENT", "test cleanup")

def run():
    c = conn("postgres"); cur = c.cursor()
    cur.execute("SELECT current_setting('server_version_num'), current_setting('fsync'), current_setting('synchronous_commit')")
    v, fs, sc = cur.fetchone(); c.close()
    check("ENV durability settings read back (fsync=on, synchronous_commit=on)", fs == "on" and sc == "on", f"server_version_num={v}")
    check("ENV exact PostgreSQL 18.7", v == "180007", v)
    if v != "180007" or fs != "on" or sc != "on": return 1

    # --- A02/A33/A49/A50: concurrent admission of two DIFFERENT authorizations, same service
    a1, a2 = new_auth(), new_auth()
    res = {}
    barrier = threading.Barrier(2)
    def worker(name, auth):
        barrier.wait()
        try: res[name] = ("ok", admit(auth))
        except psycopg2.Error as e: res[name] = ("err", (e.pgerror or "").splitlines()[0])
    ts = [threading.Thread(target=worker, args=(n, a)) for n, a in (("t1", a1), ("t2", a2))]
    [t.start() for t in ts]; [t.join() for t in ts]
    oks = [v for v in res.values() if v[0] == "ok"]; errs = [v for v in res.values() if v[0] == "err"]
    check("A50 concurrent different-authorization race: exactly one admitted", len(oks) == 1 and len(errs) == 1,
          f"errors={[e[1] for e in errs]}")
    check("A49 no takeover: loser rejected with BARRIER_HELD", errs and "BARRIER_HELD" in errs[0][1])
    win_op, (_, win_gen, _, _) = oks[0][1]

    # --- 20-way stress on the same barrier
    auths = [new_auth() for _ in range(20)]
    ok_count = [0]; lock = threading.Lock(); b2 = threading.Barrier(20)
    def w2(a):
        b2.wait()
        try: admit(a);
        except psycopg2.Error: return
        with lock: ok_count[0] += 1
    ts = [threading.Thread(target=w2, args=(a,)) for a in auths]; [t.start() for t in ts]; [t.join() for t in ts]
    check("A02 20 concurrent admissions while barrier held: zero admitted", ok_count[0] == 0, f"admitted={ok_count[0]}")

    # --- direct INSERT bypassing functions must hit the partial unique index (DB-enforced, not convention)
    c = conn("postgres"); cur = c.cursor(); cur.execute("SET ROLE vdeploy_owner")
    a3 = new_auth()
    try:
        cur.execute("""INSERT INTO vdeploy.operation(op_id,epoch_id,generation,auth_id,service_key,environment,sha,evidence_digest,state)
                       SELECT gen_random_uuid(), epoch_id, 999999, %s, service_key, environment, sha, evidence_digest, 'ADMITTED'
                       FROM vdeploy.authorization WHERE auth_id=%s""", (a3, a3))
        check("I1 barrier enforced by unique index even for owner-level INSERT", False)
    except psycopg2.errors.UniqueViolation as e:
        check("I1 barrier enforced by unique index even for owner-level INSERT", "one_unresolved_operation" in str(e))
    c.close()

    # --- idempotent replay with the same op id; reuse with another op id rejected
    _, row = admit(a1 if res.get("t1", ("",))[0] == "ok" else a2, op=win_op)
    check("N1 idempotent replay with same op_id returns existing operation", row[3] is True and row[1] == win_gen)
    win_auth = a1 if res["t1"][0] == "ok" else a2
    expect_error("A03/A41 same authorization with new op_id rejected", lambda: admit(win_auth), "ALREADY_CONSUMED")

    # --- A53 invalid transitions
    expect_error("A53 ADMITTED -> QUALIFIED rejected", lambda: transition("vdeploy_reconcile", win_op, win_gen, "ADMITTED", "QUALIFIED"), "TRANSITION_NOT_PERMITTED")
    expect_error("A32 stale generation rejected", lambda: transition("vdeploy_admit", win_op, win_gen - 1 if win_gen > 1 else win_gen + 1, "ADMITTED", "SEND_INTENT"), "STALE_GENERATION")
    expect_error("L1 wrong claimed from-state rejected", lambda: transition("vdeploy_admit", win_op, win_gen, "SEND_INTENT", "PROVIDER_ACCEPTED"), "STATE_MISMATCH")

    # --- SEND_INTENT then revocation => stop requested, barrier still held (no auto release)
    transition("vdeploy_admit", win_op, win_gen, "ADMITTED", "SEND_INTENT", "synthetic send intent")
    ing = conn("vdeploy_ingest"); cur = ing.cursor()
    _comment[0] += 1
    cur.execute("SELECT vdeploy.ingest_revocation(%s,%s,%s)", (win_auth, _comment[0], now())); r = cur.fetchone()[0]; ing.close()
    check("A52 revocation after send intent recorded as STOP_REQUESTED_AFTER_INTENT", r == "STOP_REQUESTED_AFTER_INTENT", r)
    expect_error("A64 barrier retained after stop request (new admission rejected)", lambda: admit(new_auth()), "BARRIER_HELD")
    expect_error("A65 admit role cannot release unresolved op to terminal", lambda: transition("vdeploy_admit", win_op, win_gen, "SEND_INTENT", "RECONCILED_FAILED"), "TRANSITION_NOT_PERMITTED")
    transition("vdeploy_admit", win_op, win_gen, "SEND_INTENT", "RECONCILIATION_REQUIRED", "synthetic timeout: outcome unknown")
    expect_error("R1 terminal release without reconciliation evidence rejected", lambda: transition("vdeploy_reconcile", win_op, win_gen, "RECONCILIATION_REQUIRED", "RECONCILED_FAILED"), "EVIDENCE_REQUIRED")
    expect_error("R2 R2-C transition (OBSERVED_LIVE) unavailable in R2-A", lambda: transition("vdeploy_reconcile", win_op, win_gen, "RECONCILIATION_REQUIRED", "OBSERVED_LIVE", evd="0"*64), "NOT_AVAILABLE_IN_STAGE")
    ing = conn("vdeploy_ingest"); cur = ing.cursor()
    cur.execute("SELECT vdeploy.ingest_evidence(%s,%s,%s,%s,%s)", (SVC, ENV, SHA, now(), '{"reconciliation":"synthetic provider shows no deploy"}'))
    recon = cur.fetchone()[0]; ing.close()
    transition("vdeploy_reconcile", win_op, win_gen, "RECONCILIATION_REQUIRED", "RECONCILED_FAILED", "reconciled with evidence", evd=recon)
    a_next = new_auth(); op_n, row_n = admit(a_next)
    check("I2 barrier released only after evidenced terminal state; next admission succeeds", row_n[2] == "ADMITTED")
    check("A31 generation strictly increases", row_n[1] > win_gen, f"{win_gen} -> {row_n[1]}")

    # --- revocation before intent releases (nothing was sent)
    ing = conn("vdeploy_ingest"); cur = ing.cursor(); _comment[0] += 1
    cur.execute("SELECT vdeploy.ingest_revocation(%s,%s,%s)", (a_next, _comment[0], now())); r = cur.fetchone()[0]; ing.close()
    check("K1 revocation after consumption but before intent releases barrier", r == "REVOKED_AFTER_CONSUMPTION_BEFORE_INTENT", r)
    # --- revoked-before-admission
    a_rev = new_auth(); ing = conn("vdeploy_ingest"); cur = ing.cursor(); _comment[0] += 1
    cur.execute("SELECT vdeploy.ingest_revocation(%s,%s,%s)", (a_rev, _comment[0], now())); ing.close()
    expect_error("A18 revoked authorization cannot be admitted", lambda: admit(a_rev), "REVOKED")

    # --- A34 simultaneous revocation and SEND_INTENT: linearisable, never both
    outcomes = []
    for i in range(10):
        a = new_auth(); op, row = admit(a)
        rr = {}
        b3 = threading.Barrier(2)
        def do_intent():
            b3.wait()
            try: transition("vdeploy_admit", op, row[1], "ADMITTED", "SEND_INTENT", "race"); rr["intent"] = True
            except psycopg2.Error: rr["intent"] = False
        def do_revoke():
            b3.wait()
            ic = conn("vdeploy_ingest"); cu = ic.cursor(); _comment[0] += 1000
            cu.execute("SELECT vdeploy.ingest_revocation(%s,%s,%s)", (a, _comment[0], now())); rr["rev"] = cu.fetchone()[0]; ic.close()
        ts = [threading.Thread(target=do_intent), threading.Thread(target=do_revoke)]; [t.start() for t in ts]; [t.join() for t in ts]
        consistent = (rr["intent"] and rr["rev"] == "STOP_REQUESTED_AFTER_INTENT") or (not rr["intent"] and rr["rev"] == "REVOKED_AFTER_CONSUMPTION_BEFORE_INTENT")
        outcomes.append((consistent, rr["intent"], rr["rev"]))
        # cleanup: bring to terminal
        if rr["intent"]:
            transition("vdeploy_admit", op, row[1], "SEND_INTENT", "RECONCILIATION_REQUIRED", "cleanup")
            ic = conn("vdeploy_ingest"); cu = ic.cursor(); cu.execute("SELECT vdeploy.ingest_evidence(%s,%s,%s,%s,%s)", (SVC, ENV, SHA, now(), json.dumps({"c": i, "n": str(uuid.uuid4())}))); e = cu.fetchone()[0]; ic.close()
            transition("vdeploy_reconcile", op, row[1], "RECONCILIATION_REQUIRED", "RECONCILED_FAILED", "cleanup", evd=e)
    both = sum(1 for o in outcomes if o[1])
    check("A34 revocation/intent race linearisable in 10/10 rounds", all(o[0] for o in outcomes), f"intent-won={both}, revoke-won={10-both}")

    # --- A19/A35 freshness and clock skew, A61 epoch, CHECK constraints
    expect_error("A19 stale evidence (6 min) rejected", lambda: admit(new_auth(observed_offset=-360)), "EVIDENCE_STALE")
    expect_error("A35 evidence from future (+90 s) rejected", lambda: admit(new_auth(observed_offset=90)), "EVIDENCE_FROM_FUTURE")
    expect_error("T1 authorization TTL > 30 min rejected by CHECK", lambda: new_auth(ttl_min=31), "authorization_check")
    a_exp = new_auth(ttl_sec=2); time.sleep(3)
    expect_error("T2 expired authorization rejected", lambda: admit(a_exp), "AUTHORIZATION_EXPIRED")
    ing = conn("vdeploy_ingest"); cur = ing.cursor()
    expect_error("A05 non-canonical SHA (uppercase hex) rejected", lambda: cur.execute("SELECT vdeploy.ingest_evidence(%s,%s,%s,%s,%s)", (SVC, ENV, "A"*40, now(), "{}")), "sha_check")
    ing.close()
    a_old = new_auth()
    c = conn("postgres"); cur = c.cursor(); cur.execute("SET ROLE vdeploy_owner")
    cur.execute("UPDATE vdeploy.authority_epoch SET is_current=false WHERE is_current")
    new_epoch = str(uuid.uuid4())
    cur.execute("INSERT INTO vdeploy.authority_epoch(epoch_id, db_system_identifier, reason) VALUES (%s, 2, 'restore drill: new epoch')", (new_epoch,))
    cur.execute("UPDATE vdeploy.generation_counter SET epoch_id=%s", (new_epoch,)); c.close()
    expect_error("A61 authorization from previous epoch rejected after restore epoch", lambda: admit(a_old), "PREVIOUS_EPOCH")

    # --- privileges: runtime roles have no table DML; append-only guards
    for role in ("vdeploy_admit", "vdeploy_ingest", "vdeploy_reconcile"):
        c = conn(role); cur = c.cursor()
        for sql, tag in (("INSERT INTO vdeploy.operation_event(op_id,seq,to_state,kind,actor,reason,prev_hash,event_hash) VALUES (gen_random_uuid(),1,'x','x','x','x','x','x')", "insert-receipt"),
                         ("UPDATE vdeploy.operation SET state='QUALIFIED'", "update-state"),
                         ("DELETE FROM vdeploy.revocation", "delete-revocation"),
                         ("TRUNCATE vdeploy.operation_event", "truncate"),
                         ("ALTER TABLE vdeploy.operation_event DISABLE TRIGGER ALL", "disable-trigger"),
                         ("CREATE TABLE vdeploy.evil(x int)", "create-in-schema"),
                         ("CREATE TABLE public.evil(x int)", "create-in-public")):
            try:
                cur.execute(sql); check(f"A14/A54-57 {role} {tag} denied", False)
            except psycopg2.Error as e:
                check(f"A14/A54-57 {role} {tag} denied", e.pgcode in ("42501",) or "must be owner" in str(e), e.pgcode)
        c.close()
    expect_error("A43 ingest role cannot call admit()", lambda: conn("vdeploy_ingest").cursor().execute("SELECT vdeploy.admit(gen_random_uuid(),'X-1')"), "permission denied")
    c = conn("vdeploy_reader"); cur = c.cursor()
    try: cur.execute("SELECT count(*) FROM vdeploy.operation"); check("A43 reader cannot read base tables", False)
    except psycopg2.Error as e: check("A43 reader cannot read base tables", e.pgcode == "42501")
    c = conn("vdeploy_reader"); cur = c.cursor(); cur.execute("SELECT count(*) FROM vdeploy.operation_status"); check("A43 reader can read status view", cur.fetchone()[0] >= 1)
    c = conn("postgres"); cur = c.cursor(); cur.execute("SET ROLE vdeploy_owner")
    expect_error("A15/A16 owner UPDATE of receipt blocked by trigger", lambda: cur.execute("UPDATE vdeploy.operation_event SET reason='forged'"), "APPEND_ONLY")
    expect_error("A17 owner DELETE of revocation blocked by trigger", lambda: cur.execute("DELETE FROM vdeploy.revocation"), "APPEND_ONLY")
    expect_error("A55 owner TRUNCATE of receipts blocked by trigger", lambda: cur.execute("TRUNCATE vdeploy.operation_event"), "APPEND_ONLY")
    expect_error("P07 direct state UPDATE outside transition() blocked", lambda: cur.execute("UPDATE vdeploy.operation SET state='QUALIFIED' WHERE false OR true"), "OUTSIDE_TRANSITION")
    c.close()

    # --- search_path / temp-schema shadowing: attacker objects must not be used
    g = conn("postgres"); g.cursor().execute("GRANT TEMPORARY ON DATABASE lab TO vdeploy_admit"); g.close()
    a_s = new_auth(); op_s = str(uuid.uuid4())
    c = conn("vdeploy_admit", app=f"vdeploy:{op_s}"); cur = c.cursor()
    try:
        cur.execute("CREATE TEMP TABLE operation(op_id uuid, state text)")
        cur.execute("CREATE FUNCTION pg_temp.clock_timestamp() RETURNS timestamptz LANGUAGE sql AS $$ SELECT now() - interval '1 year' $$")
        shadow = "created"
    except psycopg2.Error as e:
        shadow = f"blocked:{e.pgcode}"
    cur.execute("SET search_path = pg_temp, vdeploy, public")
    cur.execute("SELECT * FROM vdeploy.admit(%s,%s)", (op_s, a_s)); row_s = cur.fetchone(); c.close()
    g = conn("postgres"); gc = g.cursor(); gc.execute("REVOKE TEMPORARY ON DATABASE lab FROM vdeploy_admit")
    gc.execute("SELECT state FROM vdeploy.operation WHERE op_id=%s", (op_s,)); real = gc.fetchone(); g.close()
    check("T3 malicious search_path + temp shadow table/function ignored by SECURITY DEFINER admission",
          shadow == "created" and row_s[2] == "ADMITTED" and real and real[0] == "ADMITTED", shadow)
    release(op_s, row_s[1])

    # --- hash chain integrity
    c = conn("postgres"); cur = c.cursor()
    cur.execute("""SELECT count(*) FROM vdeploy.operation_event e LEFT JOIN vdeploy.operation_event p
                   ON p.op_id=e.op_id AND p.seq=e.seq-1 WHERE (e.seq=1 AND e.prev_hash<>repeat('0',64)) OR (e.seq>1 AND p.event_hash IS DISTINCT FROM e.prev_hash)""")
    check("A42 receipt hash chain links every event to its predecessor", cur.fetchone()[0] == 0)
    c.close()

    # --- N: unknown COMMIT readback
    a_u = new_auth(); op_u = str(uuid.uuid4())
    held = conn("vdeploy_admit", app=f"vdeploy:{op_u}", autocommit=False); hc = held.cursor()
    hc.execute("SELECT * FROM vdeploy.admit(%s,%s)", (op_u, a_u))      # not committed yet
    rc = conn("vdeploy_admit"); rcur = rc.cursor()
    rcur.execute("SELECT outcome FROM vdeploy.operation_outcome(%s,%s)", (op_u, a_u))
    check("A51 readback while original backend alive reports IN_PROGRESS (never NOT_COMMITTED)", rcur.fetchone()[0] == "IN_PROGRESS")
    held.commit(); held.close(); time.sleep(0.3)
    rcur.execute("SELECT outcome, generation FROM vdeploy.operation_outcome(%s,%s)", (op_u, a_u)); out = rcur.fetchone()
    check("A51a lost-ack after commit: readback reports COMMITTED", out[0] == "COMMITTED", str(out))
    gen_u = out[1]
    release(op_u, gen_u)
    a_r = new_auth(); op_r = str(uuid.uuid4())
    held = conn("vdeploy_admit", app=f"vdeploy:{op_r}", autocommit=False); hc = held.cursor()
    hc.execute("SELECT * FROM vdeploy.admit(%s,%s)", (op_r, a_r))
    # simulate connection loss before COMMIT: server-side termination
    k = conn("postgres"); k.cursor().execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name=%s", (f"vdeploy:{op_r}",)); k.close()
    time.sleep(0.5)
    rcur.execute("SELECT outcome FROM vdeploy.operation_outcome(%s,%s)", (op_r, a_r))
    check("A51b connection lost before COMMIT: readback reports NOT_COMMITTED", rcur.fetchone()[0] == "NOT_COMMITTED")
    _, row_r = admit(a_r, op=op_r)
    check("A51c safe retry with the SAME op_id after NOT_COMMITTED succeeds", row_r[2] == "ADMITTED" and row_r[3] is False)
    release(op_r, row_r[1]); rc.close()
    expect_error("N2 admission without application_name bound to op_id rejected",
                 lambda: conn("vdeploy_admit").cursor().execute("SELECT * FROM vdeploy.admit(gen_random_uuid(), %s)", (new_auth(),)), "APPLICATION_NAME")

    # --- cross-service isolation (A36)
    a_o = new_auth(service="other-worker"); op_o, row_o = admit(a_o)
    check("A36 barrier is per service: other service admits independently", row_o[2] == "ADMITTED")

    # --- A22/A40 PostgreSQL restart preserves committed state & barrier
    import subprocess
    # PostgreSQL is PID 1: stop it immediately, then restart the same container and volume.
    subprocess.run(["docker", "kill", "--signal=SIGQUIT", "vorneq-r2a-lab"], check=True, timeout=30)
    subprocess.run(["docker", "wait", "vorneq-r2a-lab"], check=True, timeout=30)
    subprocess.run(["docker", "start", "vorneq-r2a-lab"], check=True, timeout=30)
    for attempt in range(60):
        try:
            with psycopg2.connect(DSN + " user=postgres connect_timeout=2") as probe:
                with probe.cursor() as pc:
                    pc.execute("SELECT current_setting('server_version_num'), current_setting('fsync'), current_setting('synchronous_commit')")
                    if pc.fetchone() != ("180007", "on", "on"):
                        raise RuntimeError("Post-restart durability identity mismatch")
            break
        except psycopg2.OperationalError:
            time.sleep(1)
    else:
        raise RuntimeError("PostgreSQL recovery readiness timeout")
    time.sleep(2)
    c = conn("vdeploy_reader"); cur = c.cursor()
    cur.execute("SELECT state FROM vdeploy.operation_status WHERE op_id=%s", (op_o,))
    check("A22/A40 crash restart (immediate) preserves committed ADMITTED state", cur.fetchone()[0] == "ADMITTED"); c.close()
    expect_error("A64 barrier survives crash restart (no auto release)", lambda: admit(new_auth(service="other-worker")), "BARRIER_HELD")

    passed = sum(1 for r in RESULTS if r[1]); print(f"\nSUMMARY {passed}/{len(RESULTS)} checks passed")
    return 0 if passed == len(RESULTS) else 1

if __name__ == "__main__":
    seed(); sys.exit(run())
