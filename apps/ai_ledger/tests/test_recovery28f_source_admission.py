"""RECOVERY-28F-B1: source-prepare admission, disposable native PostgreSQL only.

Real 28C ledger tables, one frozen text-only account. Separate login roles.
No runtime imports, migrations, signatures, cross-database recovery or
operational qualification. A pending attempt is never automatically replaced.
"""
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from secrets import token_hex
from unittest import skipUnless

import psycopg2
from psycopg2.extras import Json
from django.db import connections, transaction
from django.test import TransactionTestCase

from apps.ai_ledger.models import BudgetReservation
from apps.ai_ledger.tests import recovery28c_transfer_lab as lab
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS
from apps.ai_ledger.tests.test_recovery28c_transfer import TransferFixture


@skipUnless(IS_PG, "native PostgreSQL source admission required")
class Recovery28FSourceAdmissionTests(TransferFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()  # checks disposable marker, DB identity and durability
        self.schema = "r28fb_" + uuid.uuid4().hex[:12]
        self.roles = {k: self.schema + "_" + k
                      for k in ("owner", "writer", "issuer", "observer", "app")}
        self.passwords = {k: token_hex(24) for k in self.roles if k != "owner"}
        self.tables = [lab.A, lab.R, lab.X, lab.I, lab.INTENT]
        self.tables += ["public." + name for name in lab.PROVIDER_TABLES]
        self.ids = {}
        for alias, expected, kind in ((LEDGER_ALIAS, lab.SOURCE_DB, "source"),
                                      ("default", lab.DEST_DB, "destination")):
            with closing(lab.connect(self.cfg[alias], expected)) as conn, conn:
                self.ids[kind] = lab.identity(conn, expected)
        self.assertNotEqual(self.ids["source"]["oid"], self.ids["destination"]["oid"])
        self.assertEqual(self.ids["source"]["cluster"], self.ids["destination"]["cluster"])
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            for kind, role in self.roles.items():
                flags = "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT"
                if kind == "owner":
                    cur.execute(f"CREATE ROLE {role} {flags} NOLOGIN")
                else:
                    cur.execute(f"CREATE ROLE {role} {flags} LOGIN PASSWORD %s",
                                [self.passwords[kind]])
        self.addCleanup(self.drop_roles)
        self.install()
        self.addCleanup(self.restore_database)

    def install(self):
        # Identifiers are fixed model table names or locally generated hex names,
        # never supplied by a caller. The test administrator is trusted.
        s, r = self.schema, self.roles
        actors = ",".join(r[k] for k in ("writer", "issuer", "observer", "app"))
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            for table in self.tables:
                cur.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid=%s::regclass",
                            [table])
                self.assertEqual(cur.fetchone()[0], "vorneq")
                cur.execute(f"ALTER TABLE {table} OWNER TO {r['owner']}")
                cur.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC,{actors}")
            self.sequences = []
            for table in (lab.A, lab.X):
                cur.execute("SELECT pg_get_serial_sequence(%s,'id')", [table])
                seq = cur.fetchone()[0]
                self.assertRegex(seq, r"^(public\.)?ai_ledger_[a-z0-9_]+$")
                self.sequences.append(seq)
                cur.execute(f"REVOKE ALL ON SEQUENCE {seq} FROM PUBLIC,{actors}")
            cur.execute(f"CREATE SCHEMA {s} AUTHORIZATION {r['owner']}")
            cur.execute(f"REVOKE ALL ON SCHEMA {s} FROM PUBLIC,{actors}")
            cur.execute(f"GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO {r['owner']}")
            cur.execute(f"SET LOCAL ROLE {r['owner']}")
            cur.execute(f"""CREATE TABLE {s}.pin (
                singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
                databases jsonb NOT NULL
            );
            CREATE TABLE {s}.admission (
                grant_id uuid PRIMARY KEY, attempt_id uuid UNIQUE NOT NULL,
                intent_id uuid UNIQUE NOT NULL, nonce uuid UNIQUE NOT NULL,
                singleton boolean UNIQUE NOT NULL DEFAULT true CHECK(singleton),
                request jsonb NOT NULL, before_state jsonb NOT NULL,
                payload_text text NOT NULL, actor_pid integer NOT NULL,
                actor_xid text NOT NULL, expires_at timestamptz NOT NULL,
                state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','applied')),
                receipt jsonb, CHECK ((state='pending' AND receipt IS NULL)
                                   OR (state='applied' AND receipt IS NOT NULL))
            );""")
            cur.execute(f"INSERT INTO {s}.pin(databases) VALUES (%s)", [Json(self.ids)])
            cur.execute(f"""CREATE FUNCTION {s}.db_identity() RETURNS jsonb
                LANGUAGE sql SET search_path=pg_catalog,pg_temp AS $$
                SELECT jsonb_build_object('database',current_database(),
                    'oid',(SELECT oid::text FROM pg_database WHERE datname=current_database()),
                    'cluster',(SELECT system_identifier::text FROM pg_control_system()))
                $$;
                CREATE FUNCTION {s}.check_db() RETURNS void LANGUAGE plpgsql
                SET search_path=pg_catalog,pg_temp AS $$
                BEGIN
                    IF {s}.db_identity() IS DISTINCT FROM
                       (SELECT databases->'source' FROM {s}.pin)
                       OR current_setting('fsync') <> 'on'
                       OR current_setting('synchronous_commit') <> 'on'
                       OR pg_is_in_recovery() THEN
                        RAISE EXCEPTION 'DB_IDENTITY_OR_DURABILITY' USING ERRCODE='42501';
                    END IF;
                END; $$;
                CREATE FUNCTION {s}.lock_scope() RETURNS void LANGUAGE plpgsql
                SET search_path=pg_catalog,pg_temp AS $$
                BEGIN
                    LOCK TABLE {','.join(self.tables)},{s}.admission
                        IN SHARE ROW EXCLUSIVE MODE;
                END; $$;
                CREATE FUNCTION {s}.ts(t timestamptz) RETURNS text LANGUAGE sql
                STABLE SET search_path=pg_catalog,pg_temp AS $$
                    SELECT CASE WHEN t IS NULL THEN NULL
                        WHEN extract(microseconds FROM t)::bigint % 1000000 = 0
                        THEN to_char(t AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS') || '+00:00'
                        ELSE to_char(t AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS.US') || '+00:00'
                    END
                $$;""")
            parts = []
            for i, table in enumerate(self.tables):
                key = "transfer_id" if table == lab.INTENT else "id"
                parts.append(f"'t{i}',(SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY t.{key}),"
                             f"'[]'::jsonb) FROM {table} t)")
            cur.execute(f"""CREATE FUNCTION {s}.snapshot() RETURNS jsonb
                LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
                SELECT jsonb_build_object({','.join(parts)}) $$;
                CREATE FUNCTION {s}.inspect() RETURNS jsonb LANGUAGE sql SECURITY DEFINER
                SET search_path=pg_catalog,pg_temp AS $$
                SELECT coalesce(jsonb_agg(to_jsonb(a) ORDER BY a.grant_id),'[]'::jsonb)
                    FROM {s}.admission a $$;""")
            cur.execute(f"""CREATE FUNCTION {s}.issue(
                g uuid, a uuid, n uuid, req jsonb, b jsonb, p text, pid integer,
                xid text, ex timestamptz) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
                SET search_path=pg_catalog,pg_temp AS $$
                BEGIN
                    IF session_user <> '{r['issuer']}' THEN
                        RAISE EXCEPTION 'ISSUER_DENIED' USING ERRCODE='42501';
                    END IF;
                    PERFORM {s}.check_db();
                    PERFORM {s}.lock_scope();
                    IF g IS NULL OR a IS NULL OR n IS NULL OR pid IS NULL OR pid <= 0
                        OR xid IS NULL OR xid !~ '^[0-9]+$'
                        OR ex IS NULL OR ex <= clock_timestamp()
                        OR ex > clock_timestamp() + interval '120 seconds'
                        OR jsonb_typeof(req) IS DISTINCT FROM 'object'
                        OR NOT (req ?& ARRAY['transfer','source','destination','environment','allowance'])
                        OR (SELECT count(*) FROM jsonb_object_keys(req)) <> 5
                        OR req->>'environment' IS DISTINCT FROM 'production'
                        OR jsonb_typeof(req->'allowance') IS DISTINCT FROM 'number'
                        OR req->>'allowance' !~ '^[1-9][0-9]{{0,18}}$'
                        OR jsonb_typeof(req->'transfer') IS DISTINCT FROM 'string'
                        OR jsonb_typeof(req->'source') IS DISTINCT FROM 'string'
                        OR jsonb_typeof(req->'destination') IS DISTINCT FROM 'string'
                        OR ((req->>'transfer')::uuid)::text IS DISTINCT FROM req->>'transfer'
                        OR ((req->>'source')::uuid)::text IS DISTINCT FROM req->>'source'
                        OR ((req->>'destination')::uuid)::text IS DISTINCT FROM req->>'destination'
                        OR (req->>'source')::uuid = (req->>'destination')::uuid
                        OR b IS DISTINCT FROM {s}.snapshot()
                        OR p IS NULL OR octet_length(p) > 1048576
                        OR EXISTS(SELECT 1 FROM {s}.admission) THEN
                        RAISE EXCEPTION 'ISSUE_DENIED' USING ERRCODE='42501';
                    END IF;
                    INSERT INTO {s}.admission(grant_id,attempt_id,intent_id,nonce,request,
                        before_state,payload_text,actor_pid,actor_xid,expires_at)
                        VALUES(g,a,(req->>'transfer')::uuid,n,req,b,p,pid,xid,ex);
                    RETURN true;
                END; $$;
                CREATE FUNCTION {s}.apply(g uuid, a uuid, n uuid, req jsonb)
                RETURNS text LANGUAGE plpgsql SECURITY DEFINER
                SET search_path=pg_catalog,pg_temp AS $$
                DECLARE
                    v {s}.admission%ROWTYPE;
                    acc {lab.A}%ROWTYPE;
                    hist jsonb;
                    expected jsonb;
                    seal text;
                    allowance numeric;
                    observed numeric;
                BEGIN
                    IF session_user <> '{r['writer']}' THEN
                        RAISE EXCEPTION 'WRITER_DENIED' USING ERRCODE='42501';
                    END IF;
                    PERFORM {s}.check_db();
                    PERFORM {s}.lock_scope();
                    SELECT * INTO v FROM {s}.admission WHERE grant_id=g FOR UPDATE;
                    IF NOT FOUND OR v.state <> 'pending'
                        OR v.attempt_id IS DISTINCT FROM a
                        OR v.nonce IS DISTINCT FROM n
                        OR v.request IS DISTINCT FROM req
                        OR v.actor_pid IS DISTINCT FROM pg_backend_pid()
                        OR v.actor_xid IS DISTINCT FROM pg_current_xact_id()::text
                        OR v.expires_at <= clock_timestamp()
                        OR v.before_state IS DISTINCT FROM {s}.snapshot() THEN
                        RAISE EXCEPTION 'ADMISSION_DENIED' USING ERRCODE='42501';
                    END IF;
                    SELECT * INTO acc FROM {lab.A}
                        WHERE ledger_id=(req->>'source')::uuid FOR UPDATE;
                    allowance := (req->>'allowance')::numeric;
                    IF NOT FOUND OR (SELECT count(*) FROM {lab.A}) <> 1
                        OR acc.emergency_stop IS DISTINCT FROM true
                        OR acc.allowed_environments IS DISTINCT FROM ''
                        OR acc.reserved_micro <> 0 OR acc.uncertain_micro <> 0
                        OR acc.consumed_before_micro <> 0
                        OR EXISTS(SELECT 1 FROM {lab.X})
                        OR EXISTS(SELECT 1 FROM {lab.I})
                        OR EXISTS(SELECT 1 FROM {lab.INTENT})
                        OR EXISTS(SELECT 1 FROM public.ai_ledger_providertariff)
                        OR EXISTS(SELECT 1 FROM public.ai_ledger_providerbudgetaccount)
                        OR EXISTS(SELECT 1 FROM public.ai_ledger_providerboundreservation)
                        OR EXISTS(SELECT 1 FROM {lab.R} z
                            WHERE z.account_id <> acc.id OR z.environment <> 'production'
                                OR z.status <> 'finalized' OR z.observed_micro IS NULL
                                OR z.observed_micro < 0 OR z.observed_micro > z.reserved_micro)
                        THEN RAISE EXCEPTION 'SOURCE_SCOPE' USING ERRCODE='42501';
                    END IF;
                    SELECT coalesce(sum(z.observed_micro),0),
                        coalesce(jsonb_agg(jsonb_build_array(z.id,z.environment,z.service_id,
                            z.git_sha,z.actor_id,z.reserved_micro,z.observed_micro,z.input_tokens,
                            z.output_tokens,z.status,z.outcome,{s}.ts(z.created_at),
                            {s}.ts(z.settled_at)) ORDER BY z.id),'[]'::jsonb)
                        INTO observed,hist FROM {lab.R} z WHERE z.account_id=acc.id;
                    IF observed IS DISTINCT FROM acc.finalized_micro::numeric
                        OR allowance < observed
                        OR allowance > acc.total_allowance_micro::numeric
                                       - acc.safety_reserve_micro::numeric
                        OR allowance > 9223372036854775807 THEN
                        RAISE EXCEPTION 'SOURCE_CAP' USING ERRCODE='42501';
                    END IF;
                    expected := jsonb_build_object('request',req,'databases',
                        (SELECT databases FROM {s}.pin),'source_pk',acc.id,
                        'account',to_jsonb(acc)-'id'-'updated_at','rows',hist);
                    IF v.payload_text::jsonb IS DISTINCT FROM expected THEN
                        RAISE EXCEPTION 'PAYLOAD_BINDING' USING ERRCODE='42501';
                    END IF;
                    seal := encode(sha256(convert_to('vorneq-r28c-intent-v1:' ||
                                                      v.payload_text,'UTF8')),'hex');
                    INSERT INTO {lab.INTENT}(transfer_id,source_ledger,environment,
                        destination_ledger,digest,payload,state)
                        VALUES(v.intent_id,acc.ledger_id,'production',
                            (req->>'destination')::uuid,seal,expected,'prepared');
                    INSERT INTO {lab.X}(account_id,note,amount_micro,recorded_at)
                        VALUES(acc.id,'allocation:production:' || (req->>'destination'),
                               allowance::bigint,clock_timestamp());
                    UPDATE {s}.admission SET state='applied',
                        receipt=jsonb_build_object('grant',g,'attempt',a,'nonce',n,
                            'intent',v.intent_id,'digest',seal,'phase','source_prepare',
                            'request',req,'databases',(SELECT databases FROM {s}.pin),
                            'actor_xid',v.actor_xid,
                            'before',v.before_state,'after',{s}.snapshot())
                        WHERE grant_id=g;
                    RETURN seal;
                END; $$;""")
            cur.execute("RESET ROLE")
            cur.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA {s} FROM PUBLIC,{actors}")
            cur.execute(f"REVOKE ALL ON ALL FUNCTIONS IN SCHEMA {s} FROM PUBLIC,{actors}")
            cur.execute(f"GRANT USAGE ON SCHEMA {s} TO {r['writer']},{r['issuer']},{r['observer']}")
            cur.execute(f"GRANT EXECUTE ON FUNCTION {s}.issue(uuid,uuid,uuid,jsonb,jsonb,text,integer,text,timestamptz) TO {r['issuer']}")
            cur.execute(f"GRANT EXECUTE ON FUNCTION {s}.apply(uuid,uuid,uuid,jsonb) TO {r['writer']}")
            cur.execute(f"GRANT EXECUTE ON FUNCTION {s}.snapshot(),{s}.inspect() TO {r['observer']}")

    def restore_database(self):
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute(f"DROP SCHEMA {self.schema} CASCADE")
            for table in self.tables:
                cur.execute(f"ALTER TABLE {table} OWNER TO vorneq")
            for role in self.roles.values():
                cur.execute(f"DROP OWNED BY {role}")

    def drop_roles(self):
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            for role in self.roles.values():
                cur.execute(f"DROP ROLE {role}")

    def open(self, kind):
        return psycopg2.connect(host="postgres", port=5432, dbname=lab.SOURCE_DB,
                                user=self.roles[kind], password=self.passwords[kind],
                                connect_timeout=5,
                                options="-c statement_timeout=12000 -c lock_timeout=8000 -c timezone=UTC")

    def read(self, function):
        with closing(self.open("observer")) as conn, conn:
            return lab.scalar(conn, f"SELECT {self.schema}.{function}()")

    def payload(self):
        with closing(lab.connect(self.cfg[LEDGER_ALIAS], lab.SOURCE_DB)) as conn, conn:
            _, payload = lab.source_snapshot(conn, self.request, self.ids)
            return payload

    def admission(self, writer, *, request=None, payload=None, before=None):
        pid, xid = lab.query(writer, "SELECT pg_backend_pid(),pg_current_xact_id()::text")[0]
        return dict(g=str(uuid.uuid4()), a=str(uuid.uuid4()), n=str(uuid.uuid4()),
                    request=self.request if request is None else request,
                    payload=lab.canonical(self.payload() if payload is None else payload),
                    before=self.read("snapshot") if before is None else before, pid=pid, xid=xid)

    def issue(self, grant, expires=None):
        with closing(self.open("issuer")) as conn, conn:
            return lab.scalar(conn, f"SELECT {self.schema}.issue(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                              [grant["g"],grant["a"],grant["n"],Json(grant["request"]),
                               Json(grant["before"]),grant["payload"],grant["pid"],grant["xid"],
                               expires or datetime.now(timezone.utc)+timedelta(seconds=90)])

    def apply(self, writer, grant):
        return lab.scalar(writer, f"SELECT {self.schema}.apply(%s,%s,%s,%s)",
                          [grant["g"],grant["a"],grant["n"],Json(grant["request"])])

    def denied(self, conn, sql, args=()):
        with self.assertRaises(psycopg2.Error) as err:
            lab.query(conn, sql, args)
        self.assertEqual(err.exception.pgcode, "42501")
        conn.rollback()

    def assert_prepared(self, grant, seal):
        self.assert_shape("prepared", False)
        self.assertEqual(seal, lab.digest(self.payload()))
        with closing(lab.connect(self.cfg[LEDGER_ALIAS], lab.SOURCE_DB)) as conn, conn:
            self.assertEqual(lab.verify_intent(lab.intent_row(conn, self.request),
                                              self.request, self.payload()), (seal, "prepared"))
        rows = self.read("inspect")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "applied")
        self.assertEqual(rows[0]["receipt"]["digest"], seal)
        self.assertEqual(rows[0]["receipt"]["grant"], grant["g"])
        self.assertEqual(rows[0]["receipt"]["attempt"], grant["a"])
        self.assertEqual(rows[0]["receipt"]["after"], self.read("snapshot"))

    def test_exact_source_prepare_and_committed_grant_cannot_replay(self):
        with closing(self.open("writer")) as writer:
            grant = self.admission(writer)
            self.assertTrue(self.issue(grant))
            seal = self.apply(writer, grant)
            writer.commit()
            self.assert_prepared(grant, seal)
            with self.assertRaises(psycopg2.Error) as err:
                self.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            writer.rollback()
        self.assert_prepared(grant, seal)

    def test_direct_dml_and_owner_assumption_denied(self):
        for kind in ("writer", "issuer", "observer", "app"):
            with closing(self.open(kind)) as conn:
                for table in self.tables + [self.schema+".admission", self.schema+".pin"]:
                    key = "transfer_id" if table == lab.INTENT else (
                        "grant_id" if table.endswith(".admission") else
                        "singleton" if table.endswith(".pin") else "id")
                    for sql in (f"INSERT INTO {table} DEFAULT VALUES",
                                f"UPDATE {table} SET {key}={key} WHERE false",
                                f"DELETE FROM {table} WHERE false", f"TRUNCATE {table}"):
                        self.denied(conn, sql)
                self.denied(conn, f"SET ROLE {self.roles['owner']}")
                for seq in self.sequences:
                    self.denied(conn, "SELECT nextval(%s::regclass)", [seq])
        self.assert_shape(None, False)

    def test_rolled_back_mutation_cannot_reuse_transaction_bound_grant(self):
        with closing(self.open("writer")) as writer:
            grant = self.admission(writer)
            self.assertTrue(self.issue(grant))
            self.apply(writer, grant)
            writer.rollback()
            self.assert_shape(None, False)
            self.assertEqual(self.read("inspect")[0]["state"], "pending")
            with self.assertRaises(psycopg2.Error) as err:
                self.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            writer.rollback()
            new = self.admission(writer)
            with self.assertRaises(psycopg2.Error) as err:
                self.issue(new)
            self.assertEqual(err.exception.pgcode, "42501")
            writer.rollback()
        self.assert_shape(None, False)

    def test_before_state_drift_denied(self):
        with closing(self.open("writer")) as writer:
            grant = self.admission(writer)
            self.assertTrue(self.issue(grant))
            # Trusted disposable fixture simulates state drift after admission.
            BudgetReservation.objects.using(LEDGER_ALIAS).update(actor_id=999)
            with self.assertRaises(psycopg2.Error) as err:
                self.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            writer.rollback()
        self.assert_shape(None, False)

    def test_cap_exceeded_denied_with_exact_issued_request(self):
        with closing(self.open("writer")) as writer:
            request = dict(self.request, allowance=self.src.total_allowance_micro+1)
            payload = dict(self.payload(), request=request)
            grant = self.admission(writer, request=request, payload=payload)
            self.assertTrue(self.issue(grant))
            with self.assertRaises(psycopg2.Error) as err:
                self.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            self.assertIn("SOURCE_CAP", str(err.exception))
            writer.rollback()
        self.assert_shape(None, False)

    def test_payload_tampering_denied(self):
        with closing(self.open("writer")) as writer:
            payload = self.payload()
            payload["account"]["finalized_micro"] += 1
            grant = self.admission(writer, payload=payload)
            self.assertTrue(self.issue(grant))
            with self.assertRaises(psycopg2.Error) as err:
                self.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            self.assertIn("PAYLOAD_BINDING", str(err.exception))
            writer.rollback()
        self.assert_shape(None, False)

    def test_eight_concurrent_issuers_only_one_admission(self):
        with closing(self.open("writer")) as writer:
            initial = self.admission(writer)
            grants = [dict(initial,g=str(uuid.uuid4()),a=str(uuid.uuid4()),n=str(uuid.uuid4()))
                      for _ in range(8)]
            def attempt(grant):
                try:
                    self.issue(grant)
                    return grant
                except psycopg2.Error as exc:
                    self.assertEqual(exc.pgcode, "42501")
                    return None
            with ThreadPoolExecutor(max_workers=8) as pool:
                accepted = [item for item in pool.map(attempt, grants) if item is not None]
            self.assertEqual(len(accepted), 1)
            seal = self.apply(writer, accepted[0])
            writer.commit()
            self.assert_prepared(accepted[0], seal)

    def test_missing_and_wrong_attempt_binding_denied(self):
        with closing(self.open("writer")) as writer:
            grant = self.admission(writer)
            with self.assertRaises(psycopg2.Error) as err:
                self.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            writer.rollback()
            grant = self.admission(writer)
            self.assertTrue(self.issue(grant))
            for altered in (
                dict(grant, a=str(uuid.uuid4())),
                dict(grant, n=str(uuid.uuid4())),
                dict(grant, request=dict(self.request, allowance=5001)),
            ):
                # A savepoint demonstrates rejected calls do not write rows.
                # It does not constitute a new transaction or a retry grant.
                lab.query(writer, "SAVEPOINT negative_probe")
                with self.assertRaises(psycopg2.Error) as err:
                    self.apply(writer, altered)
                self.assertEqual(err.exception.pgcode, "42501")
                lab.query(writer, "ROLLBACK TO SAVEPOINT negative_probe")
                lab.query(writer, "RELEASE SAVEPOINT negative_probe")
            writer.rollback()
        self.assert_shape(None, False)
        self.assertEqual(self.read("inspect")[0]["state"], "pending")

    def test_expired_grant_denied(self):
        with closing(self.open("writer")) as writer:
            grant = self.admission(writer)
            with self.assertRaises(psycopg2.Error) as err:
                self.issue(grant, datetime.now(timezone.utc)-timedelta(seconds=1))
            self.assertEqual(err.exception.pgcode, "42501")
            self.assertEqual(self.read("inspect"), [])
            self.assertTrue(self.issue(grant, datetime.now(timezone.utc)+timedelta(seconds=5)))
            lab.query(writer, "SELECT pg_sleep(5.2)")
            with self.assertRaises(psycopg2.Error) as err:
                self.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            writer.rollback()
        self.assert_shape(None, False)

    def test_effective_acl_and_function_separation(self):
        s, r = self.schema, self.roles
        with connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute("SELECT rolcanlogin,rolsuper,rolcreaterole,rolcreatedb,"
                        "rolreplication,rolbypassrls FROM pg_roles WHERE rolname=%s",
                        [r["owner"]])
            self.assertEqual(cur.fetchone(), (False,)*6)
            for kind in ("writer","issuer","observer","app"):
                role = r[kind]
                cur.execute("SELECT pg_has_role(%s,%s,'MEMBER'),"
                            "has_schema_privilege(%s,'public','CREATE')",
                            [role,r["owner"],role])
                self.assertEqual(cur.fetchone(), (False,False))
                for other in self.roles.values():
                    if other != role:
                        cur.execute("SELECT pg_has_role(%s,%s,'MEMBER')", [role,other])
                        self.assertFalse(cur.fetchone()[0])
                for table in self.tables + [s+".admission",s+".pin"]:
                    cur.execute("SELECT pg_get_userbyid(relowner),"
                                "has_table_privilege(%s,oid,'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES'),"
                                "has_any_column_privilege(%s,oid,'INSERT,UPDATE,REFERENCES') "
                                "FROM pg_class WHERE oid=%s::regclass", [role,role,table])
                    self.assertEqual(cur.fetchone(), (r["owner"],False,False))
                for seq in self.sequences:
                    cur.execute("SELECT has_sequence_privilege(%s,%s,'USAGE,SELECT,UPDATE')",
                                [role,seq])
                    self.assertFalse(cur.fetchone()[0])
                for function, allowed in (
                    (s+".issue(uuid,uuid,uuid,jsonb,jsonb,text,integer,text,timestamptz)", "issuer"),
                    (s+".apply(uuid,uuid,uuid,jsonb)", "writer"),
                    (s+".snapshot()", "observer"), (s+".inspect()", "observer"),
                    (s+".lock_scope()", None), (s+".check_db()", None),
                ):
                    cur.execute("SELECT has_function_privilege(%s,%s,'EXECUTE')",
                                [role,function])
                    self.assertEqual(cur.fetchone()[0], kind == allowed)
        self.assert_shape(None, False)

    def test_eight_writers_one_grant_only_bound_session_commits(self):
        from threading import Barrier

        with closing(self.open("writer")) as writer:
            grant = self.admission(writer)
            self.assertTrue(self.issue(grant))
            gate = Barrier(8)

            def foreign_session(_index):
                with closing(self.open("writer")) as conn:
                    gate.wait(timeout=20)
                    try:
                        self.apply(conn, grant)
                        conn.commit()
                        return "unexpected_commit"
                    except psycopg2.Error as exc:
                        conn.rollback()
                        return exc.pgcode

            with ThreadPoolExecutor(max_workers=7) as pool:
                futures = [pool.submit(foreign_session, i) for i in range(7)]
                gate.wait(timeout=20)
                seal = self.apply(writer, grant)
                writer.commit()
                self.assertEqual([f.result(timeout=30) for f in futures], ["42501"]*7)
            self.assert_prepared(grant, seal)
