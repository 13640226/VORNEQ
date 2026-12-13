"""RECOVERY-28B: disposable native PostgreSQL authority/ACL contract LAB.

Test-only prototype. No runtime import, live installer, provider, or migration.
The issuer is a synthetic trust boundary, not a verified external receipt.
"""
import ipaddress
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from datetime import datetime, timedelta, timezone
from secrets import token_hex
from threading import Barrier
from unittest import skipUnless

import psycopg2
from django.conf import settings
from django.db import connections, transaction
from django.test import TransactionTestCase

from apps.ai_ledger.management.commands.ledger_reconciliation_report import REQUIRED_TABLES
from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS


@skipUnless(IS_PG, "native PostgreSQL role qualification required")
class Recovery28BAuthorityTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def guard_disposable(self):
        # Never provision roles or change ownership on a configured live ledger.
        self.assertEqual(os.environ.get("VORNEQ_QUARANTINE_CI_DB_TEST_MODE"),
                         "DISPOSABLE_DJANGO_TEST_ONLY")
        self.assertEqual(settings.VORNEQ_ENV, "development")
        self.assertFalse(settings.VORNEQ_AI_LEDGER_ENABLED)
        self.assertFalse(os.environ.get("VORNEQ_AI_LEDGER_DATABASE_URL"))
        self.assertFalse(any(key.startswith("RENDER_") for key in os.environ))
        self.assertEqual(LEDGER_ALIAS, "ai_ledger")
        conn = connections[LEDGER_ALIAS]
        self.assertEqual(conn.settings_dict["HOST"], "postgres")
        self.assertEqual(conn.settings_dict["NAME"], "test_vorneq_ai_ledger")
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), session_user, current_user, "
                        "host(inet_server_addr()), current_setting('server_version_num'), "
                        "current_setting('fsync'), current_setting('synchronous_commit'), "
                        "pg_is_in_recovery()")
            db, session, role, address, version, fsync, sync, recovery = cur.fetchone()
            self.assertEqual((db, session, role), ("test_vorneq_ai_ledger", "vorneq", "vorneq"))
            ip = ipaddress.ip_address(address)
            self.assertTrue(ip.is_private and not ip.is_loopback)
            self.assertIn(int(version) // 10000, (16, 18))
            self.assertEqual((fsync, sync, recovery), ("on", "on", False))
            cur.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
            self.assertTrue(cur.fetchone()[0])
        self.host = conn.settings_dict["HOST"]
        self.port = conn.settings_dict["PORT"] or 5432
        self.db = db

    def init_roles(self):
        prefix = "r28b_" + uuid.uuid4().hex[:12]
        self.schema = prefix
        self.roles = {kind: prefix + "_" + kind
                      for kind in ("owner", "writer", "app", "issuer", "executor")}
        self.passwords = {kind: token_hex(24) for kind in ("app", "issuer", "executor")}
        self.tables = tuple("public." + name for name in REQUIRED_TABLES)
        self.account_table = "public.ai_ledger_budgetaccount"
        self.res_table = "public.ai_ledger_budgetreservation"
        self.grants = self.schema + ".admission"
        self.apply = self.schema + ".apply"
        self.columns = ("grant_id,account_id,reservation_id,operation,environment,"
                        "actor_id,service_id,git_sha,amount,input_tokens,output_tokens,expires_at")

    def install(self):
        r, s = self.roles, self.schema
        # Identifiers here are constants or generated lowercase hex identifiers;
        # no caller input is interpolated into DDL.
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            for table in self.tables:
                cur.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = %s::regclass",
                            [table])
                self.assertEqual(cur.fetchone()[0], "vorneq")
            for kind, role in r.items():
                flags = "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT"
                if kind in self.passwords:
                    cur.execute(f"CREATE ROLE {role} {flags} LOGIN PASSWORD %s", [self.passwords[kind]])
                else:
                    cur.execute(f"CREATE ROLE {role} {flags} NOLOGIN")
            for table in self.tables:
                cur.execute(f"ALTER TABLE {table} OWNER TO {r['owner']}")
                cur.execute(f"GRANT SELECT ON TABLE {table} TO {r['app']}")
            cur.execute(f"CREATE SCHEMA {s} AUTHORIZATION {r['owner']}")
            cur.execute(f"REVOKE ALL ON SCHEMA {s} FROM PUBLIC")
            cur.execute(f"GRANT USAGE ON SCHEMA {s} TO {r['writer']}, {r['app']}, "
                        f"{r['issuer']}, {r['executor']}")
            cur.execute(f"""
                CREATE TABLE {self.grants} (
                    grant_id uuid PRIMARY KEY,
                    account_id bigint NOT NULL CHECK(account_id > 0),
                    reservation_id uuid NOT NULL,
                    operation text NOT NULL CHECK(operation IN ('reserve','finalize','uncertain')),
                    environment text NOT NULL CHECK(environment IN ('staging','production')),
                    actor_id bigint NOT NULL CHECK(actor_id > 0),
                    service_id text NOT NULL CHECK(service_id = 'r28b-synthetic'),
                    git_sha text NOT NULL CHECK(git_sha ~ '^[0-9a-f]{{40}}$'),
                    amount bigint NOT NULL CHECK(amount > 0),
                    input_tokens integer,
                    output_tokens integer,
                    issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
                    expires_at timestamptz NOT NULL,
                    used_at timestamptz,
                    CHECK(expires_at <= issued_at + interval '5 minutes'),
                    CHECK((operation = 'finalize' AND input_tokens IS NOT NULL AND output_tokens IS NOT NULL
                           AND input_tokens BETWEEN 0 AND 10000000 AND output_tokens BETWEEN 0 AND 10000000)
                          OR (operation <> 'finalize' AND input_tokens IS NULL AND output_tokens IS NULL))
                )
            """)
            cur.execute(f"ALTER TABLE {self.grants} OWNER TO {r['owner']}")
            cur.execute(f"REVOKE ALL ON TABLE {self.grants} FROM PUBLIC")
            cur.execute(f"GRANT INSERT ({self.columns}) ON TABLE {self.grants} TO {r['issuer']}")
            cur.execute(f"GRANT SELECT, UPDATE(used_at) ON TABLE {self.grants} TO {r['writer']}")
            cur.execute(f"GRANT SELECT, UPDATE(reserved_micro, finalized_micro, uncertain_micro) "
                        f"ON TABLE {self.account_table} TO {r['writer']}")
            cur.execute(f"GRANT SELECT, INSERT, UPDATE(status, observed_micro, input_tokens, "
                        f"output_tokens, outcome, settled_at) ON TABLE {self.res_table} TO {r['writer']}")
            cur.execute(f"GRANT SELECT ON TABLE public.ai_ledger_externalusagerecord TO {r['writer']}")
            cur.execute(self.function_sql())
            cur.execute(f"ALTER FUNCTION {self.apply}(uuid) OWNER TO {r['writer']}")
            cur.execute(f"REVOKE ALL ON FUNCTION {self.apply}(uuid) FROM PUBLIC")
            cur.execute(f"GRANT EXECUTE ON FUNCTION {self.apply}(uuid) TO {r['executor']}")

    def function_sql(self):
        return f"""
        CREATE FUNCTION {self.apply}(p_grant uuid) RETURNS text
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $r28b$
        DECLARE
            g {self.grants}%ROWTYPE;
            a {self.account_table}%ROWTYPE;
            v {self.res_table}%ROWTYPE;
            observed numeric;
            final_state text;
        BEGIN
            SELECT * INTO g FROM {self.grants} WHERE grant_id=p_grant FOR UPDATE;
            IF NOT FOUND OR g.used_at IS NOT NULL OR g.expires_at <= clock_timestamp() THEN
                RAISE EXCEPTION 'HOLD_ADMISSION' USING ERRCODE='42501';
            END IF;
            SELECT * INTO a FROM {self.account_table} WHERE id=g.account_id FOR UPDATE;
            IF NOT FOUND THEN RAISE EXCEPTION 'HOLD_ACCOUNT' USING ERRCODE='42501'; END IF;
            IF a.reserved_micro <> COALESCE((SELECT sum(reserved_micro) FROM {self.res_table}
                    WHERE account_id=a.id AND status='reserved'),0)
               OR a.uncertain_micro <> COALESCE((SELECT sum(reserved_micro) FROM {self.res_table}
                    WHERE account_id=a.id AND status='uncertain'),0)
               OR a.finalized_micro <> COALESCE((SELECT sum(observed_micro) FROM {self.res_table}
                    WHERE account_id=a.id AND status='finalized'),0)
               OR EXISTS (SELECT 1 FROM {self.res_table} WHERE account_id=a.id
                          AND status='finalized' AND (observed_micro IS NULL OR observed_micro < 0))
            THEN RAISE EXCEPTION 'HOLD_CONSERVATION' USING ERRCODE='42501'; END IF;
            IF g.operation = 'reserve' THEN
                IF a.emergency_stop OR NOT(g.environment = ANY(string_to_array(a.allowed_environments, ',')))
                   OR EXISTS (SELECT 1 FROM public.ai_ledger_externalusagerecord
                              WHERE account_id=a.id AND note LIKE 'allocation:%')
                   OR a.total_allowance_micro::numeric - a.safety_reserve_micro - a.consumed_before_micro
                        - a.reserved_micro - a.finalized_micro - a.uncertain_micro < g.amount
                   OR EXISTS (SELECT 1 FROM {self.res_table} WHERE id=g.reservation_id)
                THEN RAISE EXCEPTION 'HOLD_RESERVATION' USING ERRCODE='42501'; END IF;
                INSERT INTO {self.res_table}(id,account_id,environment,service_id,git_sha,actor_id,
                        reserved_micro,status,outcome,created_at)
                    VALUES(g.reservation_id,a.id,g.environment,g.service_id,g.git_sha,g.actor_id,
                           g.amount,'reserved','',clock_timestamp());
                UPDATE {self.account_table} SET reserved_micro=reserved_micro+g.amount WHERE id=a.id;
                final_state := 'reserved';
            ELSE
                SELECT * INTO v FROM {self.res_table} WHERE id=g.reservation_id FOR UPDATE;
                IF NOT FOUND OR v.account_id<>a.id OR v.environment<>g.environment
                   OR v.actor_id<>g.actor_id OR v.service_id<>g.service_id OR v.git_sha<>g.git_sha
                   OR v.reserved_micro<>g.amount OR v.status<>'reserved' OR a.reserved_micro<g.amount
                THEN RAISE EXCEPTION 'HOLD_RESERVATION_BINDING' USING ERRCODE='42501'; END IF;
                IF g.operation = 'finalize' THEN
                    observed := ceil((g.input_tokens::numeric*a.input_price_micro_per_mtok
                               +g.output_tokens::numeric*a.output_price_micro_per_mtok)/1000000);
                    IF observed > v.reserved_micro THEN
                        RAISE EXCEPTION 'HOLD_OBSERVATION_BOUND' USING ERRCODE='42501';
                    END IF;
                    UPDATE {self.res_table} SET status='finalized', observed_micro=observed::bigint,
                        input_tokens=g.input_tokens, output_tokens=g.output_tokens,
                        outcome='synthetic-receipt', settled_at=clock_timestamp() WHERE id=v.id;
                    UPDATE {self.account_table} SET reserved_micro=reserved_micro-g.amount,
                        finalized_micro=finalized_micro+observed::bigint WHERE id=a.id;
                    final_state := 'finalized';
                ELSE
                    UPDATE {self.res_table} SET status='uncertain', outcome='synthetic-uncertain',
                        settled_at=clock_timestamp() WHERE id=v.id;
                    UPDATE {self.account_table} SET reserved_micro=reserved_micro-g.amount,
                        uncertain_micro=uncertain_micro+g.amount WHERE id=a.id;
                    final_state := 'uncertain';
                END IF;
            END IF;
            UPDATE {self.grants} SET used_at=clock_timestamp() WHERE grant_id=p_grant;
            RETURN final_state;
        END;
        $r28b$
        """

    def cleanup(self):
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute(f"DROP SCHEMA {self.schema} CASCADE")
            for table in self.tables:
                cur.execute(f"ALTER TABLE {table} OWNER TO vorneq")
            for role in self.roles.values():
                # Roles were uniquely created by this disposable LAB only.
                cur.execute(f"DROP OWNED BY {role}")
            for role in self.roles.values():
                cur.execute(f"DROP ROLE {role}")
            cur.execute("SELECT count(*) FROM pg_roles WHERE rolname = ANY(%s)",
                        [list(self.roles.values())])
            self.assertEqual(cur.fetchone()[0], 0)
            for table in self.tables:
                cur.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = %s::regclass",
                            [table])
                self.assertEqual(cur.fetchone()[0], "vorneq")

    def open(self, kind):
        conn = psycopg2.connect(host=self.host, port=self.port, dbname=self.db,
                                user=self.roles[kind], password=self.passwords[kind],
                                connect_timeout=5,
                                options="-c statement_timeout=5000 -c lock_timeout=3000")
        try:
            self.assertEqual(self.query(conn, "SELECT current_database(), session_user, current_user"),
                             (self.db, self.roles[kind], self.roles[kind]))
        except BaseException:
            conn.close()
            raise
        return conn

    @staticmethod
    def query(conn, sql, args=()):
        try:
            with conn.cursor() as cur:
                cur.execute(sql, args)
                row = cur.fetchone() if cur.description else None
            conn.commit()
            return row
        except BaseException:
            conn.rollback()
            raise

    def deny(self, conn, sql, args=()):
        try:
            with self.assertRaises(psycopg2.Error) as err, conn.cursor() as cur:
                cur.execute(sql, args)
            self.assertEqual(err.exception.pgcode, "42501")
        finally:
            # Even an unexpectedly successful negative probe must never commit.
            conn.rollback()

    def issue(self, issuer, reservation, op="reserve", amount=1000, env="staging",
              account=None, actor=7, expired=False, usage=None):
        grant = str(uuid.uuid4())
        expires = datetime.now(timezone.utc) + timedelta(seconds=-1 if expired else 120)
        vals = (grant, self.acc.pk if account is None else account, reservation, op, env,
                actor, "r28b-synthetic", h.SHA, amount,
                *(usage if usage is not None else (None, None)), expires)
        self.query(issuer, f"INSERT INTO {self.grants} ({self.columns}) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", vals)
        return grant

    def use(self, conn, grant):
        return self.query(conn, f"SELECT {self.apply}(%s::uuid)", [grant])[0]

    def deny_use(self, conn, grant):
        self.deny(conn, f"SELECT {self.apply}(%s::uuid)", [grant])

    def readback(self, reserved, finalized, uncertain):
        a = BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.acc.pk)
        rows = list(BudgetReservation.objects.using(LEDGER_ALIAS).filter(account=a))
        self.assertEqual((a.reserved_micro, a.finalized_micro, a.uncertain_micro),
                         (reserved, finalized, uncertain))
        self.assertEqual(sum(r.reserved_micro for r in rows if r.status == "reserved"), reserved)
        self.assertEqual(sum(r.observed_micro for r in rows if r.status == "finalized"), finalized)
        self.assertEqual(sum(r.reserved_micro for r in rows if r.status == "uncertain"), uncertain)
        self.assertGreaterEqual(a.remaining_micro(), 0)

    def verify_catalog(self):
        r = self.roles
        with connections[LEDGER_ALIAS].cursor() as cur:
            for kind, role in r.items():
                cur.execute("SELECT rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolreplication,"
                            " rolbypassrls FROM pg_roles WHERE rolname=%s", [role])
                self.assertEqual(cur.fetchone(), (kind in self.passwords, False, False, False, False, False))
            for kind in self.passwords:
                for other in r:
                    if kind == other:
                        continue
                    cur.execute("SELECT pg_has_role(%s,%s,'MEMBER')", [r[kind], r[other]])
                    self.assertFalse(cur.fetchone()[0])
                cur.execute("SELECT has_schema_privilege(%s,'public','CREATE'), "
                            "has_schema_privilege(%s,%s,'CREATE'), "
                            "has_database_privilege(%s,current_database(),'CREATE')",
                            [r[kind], r[kind], self.schema, r[kind]])
                self.assertEqual(cur.fetchone(), (False, False, False))
                cur.execute("SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
                            "WHERE n.nspname='public' AND p.prosecdef "
                            "AND has_function_privilege(%s,p.oid,'EXECUTE')", [r[kind]])
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                            "WHERE n.nspname='public' AND c.relkind='S' AND c.relname LIKE 'ai_ledger_%%' "
                            "AND (has_sequence_privilege(%s,c.oid,'USAGE') "
                            "OR has_sequence_privilege(%s,c.oid,'UPDATE'))", [r[kind], r[kind]])
                self.assertEqual(cur.fetchone()[0], 0)
                for table in self.tables:
                    cur.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid=%s::regclass",
                                [table])
                    self.assertEqual(cur.fetchone()[0], r["owner"])
                    for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"):
                        cur.execute("SELECT has_table_privilege(%s,%s,%s)", [r[kind], table, privilege])
                        self.assertFalse(cur.fetchone()[0], (kind, table, privilege))
                    for privilege in ("INSERT", "UPDATE", "REFERENCES"):
                        cur.execute("SELECT has_any_column_privilege(%s,%s,%s)", [r[kind], table, privilege])
                        self.assertFalse(cur.fetchone()[0], (kind, table, privilege))
                    cur.execute("SELECT has_table_privilege(%s,%s,'SELECT')", [r[kind], table])
                    self.assertEqual(cur.fetchone()[0], kind == "app")
                    cur.execute("SELECT has_table_privilege(%s,%s,'SELECT WITH GRANT OPTION')",
                                [r[kind], table])
                    self.assertFalse(cur.fetchone()[0])
                cur.execute("SELECT has_function_privilege(%s,%s,'EXECUTE')",
                            [r[kind], self.apply + "(uuid)"])
                self.assertEqual(cur.fetchone()[0], kind == "executor")
            for column in ("ledger_id", "total_allowance_micro", "safety_reserve_micro",
                           "consumed_before_micro", "allowed_environments", "emergency_stop",
                           "input_price_micro_per_mtok", "output_price_micro_per_mtok"):
                cur.execute("SELECT has_column_privilege(%s,%s,%s,'UPDATE')",
                            [r["writer"], self.account_table, column])
                self.assertFalse(cur.fetchone()[0], column)
            cur.execute("SELECT prosecdef, pg_get_userbyid(proowner), proconfig "
                        "FROM pg_proc WHERE oid=%s::regprocedure", [self.apply + "(uuid)"])
            definer, owner, config = cur.fetchone()
            self.assertTrue(definer)
            self.assertEqual(owner, r["writer"])
            self.assertIn("search_path=pg_catalog, pg_temp", config)
            cur.execute("SELECT count(*) FROM pg_proc p, LATERAL aclexplode(p.proacl) a "
                        "WHERE p.oid=%s::regprocedure AND a.grantee=0 AND a.privilege_type='EXECUTE'",
                        [self.apply + "(uuid)"])
            self.assertEqual(cur.fetchone()[0], 0)

    def test_native_authority_acl_admission_and_conservation(self):
        self.guard_disposable()
        self.init_roles()
        self.acc = h.provision(3)
        self.install()
        try:
            self.verify_catalog()
            with ExitStack() as stack:
                app, issuer, executor = [stack.enter_context(closing(self.open(kind)))
                                         for kind in ("app", "issuer", "executor")]
                for kind, principal in (("app", app), ("issuer", issuer), ("executor", executor)):
                    for table in self.tables:
                        for sql in (f"INSERT INTO {table} DEFAULT VALUES",
                                    f"UPDATE {table} SET id=id WHERE false",
                                    f"DELETE FROM {table} WHERE false",
                                    f"TRUNCATE TABLE {table}"):
                            with self.subTest(role=kind, sql=sql):
                                self.deny(principal, sql)
                    for other in self.roles:
                        if other != kind:
                            self.deny(principal, f"SET ROLE {self.roles[other]}")
                self.assertEqual(self.query(app, f"SELECT count(*) FROM {self.account_table}"), (1,))
                self.deny(issuer, f"UPDATE {self.grants} SET used_at=clock_timestamp() WHERE false")
                self.deny(executor, f"INSERT INTO {self.grants} DEFAULT VALUES")
                self.deny(app, f"INSERT INTO {self.grants} DEFAULT VALUES")

                rid = str(uuid.uuid4())
                grant = self.issue(issuer, rid)
                self.deny_use(app, grant)
                self.deny_use(issuer, grant)
                self.deny_use(executor, str(uuid.uuid4()))
                self.deny_use(executor, self.issue(issuer, str(uuid.uuid4()), expired=True))
                self.deny_use(executor, self.issue(issuer, str(uuid.uuid4()),
                                                   amount=self.acc.total_allowance_micro + 1))
                self.readback(0, 0, 0)
                self.assertEqual(self.use(executor, grant), "reserved")
                self.deny_use(executor, grant)
                self.deny_use(executor, self.issue(issuer, rid))
                self.readback(1000, 0, 0)
                self.deny_use(executor, self.issue(issuer, rid, "finalize", actor=8, usage=(100, 50)))
                self.deny_use(executor, self.issue(issuer, rid, "finalize", amount=999, usage=(100, 50)))
                self.deny_use(executor, self.issue(issuer, rid, "finalize", usage=(1000, 1000)))
                self.readback(1000, 0, 0)
                settlement = self.issue(issuer, rid, "finalize", usage=(100, 50))
                self.assertEqual(self.use(executor, settlement), "finalized")
                self.deny_use(executor, settlement)
                self.readback(0, 300, 0)

                rid2 = str(uuid.uuid4())
                grant2 = self.issue(issuer, rid2, amount=900)
                barrier = Barrier(2)

                def race():
                    with closing(self.open("executor")) as conn:
                        barrier.wait(timeout=10)
                        try:
                            return self.use(conn, grant2)
                        except psycopg2.Error as exc:
                            if exc.pgcode != "42501":
                                raise
                            return "denied"

                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(race) for _ in range(2)]
                    self.assertCountEqual([future.result(timeout=20) for future in futures],
                                          ["reserved", "denied"])
                self.readback(900, 300, 0)
                uncertain = self.issue(issuer, rid2, "uncertain", amount=900)
                self.assertEqual(self.use(executor, uncertain), "uncertain")
                self.deny_use(executor, self.issue(issuer, rid2, "finalize", amount=900, usage=(1, 1)))
                self.readback(0, 300, 900)

                BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.acc.pk).update(emergency_stop=True)
                self.deny_use(executor, self.issue(issuer, str(uuid.uuid4())))
                BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.acc.pk).update(
                    emergency_stop=False, reserved_micro=1)
                self.deny_use(executor, self.issue(issuer, str(uuid.uuid4())))
                BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.acc.pk).update(reserved_micro=0)
                ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(
                    account=self.acc, note="allocation:staging:" + str(uuid.uuid4()), amount_micro=1)
                self.deny_use(executor, self.issue(issuer, str(uuid.uuid4())))
                self.readback(0, 300, 900)
        finally:
            self.cleanup()
