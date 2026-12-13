"""RECOVERY-28E actual coordinator under separate limited PG login identities."""
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from io import StringIO
from secrets import token_hex
from unittest import skipUnless
from unittest.mock import patch

import psycopg2
from psycopg2.extras import Json
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections, transaction
from django.db.models import F
from django.test import SimpleTestCase, TransactionTestCase

from apps.ai_ledger import router
from apps.ai_ledger.durable_transfer import TransferHold
from apps.ai_ledger.management.commands.ledger_copy_to_local import Command as CopyCommand
from apps.ai_ledger.management.commands.ledger_rollback_to_shared import Command as RollbackCommand
from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests import recovery28c_transfer_lab as transfer
from apps.ai_ledger.tests import recovery28d_rollback_lab as rollback
from apps.ai_ledger.tests.recovery28e_restricted_lab import RestrictedBackend
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS
from apps.ai_ledger.tests.test_recovery28c_transfer import TransferFixture


class Recovery28EInstallerTests(SimpleTestCase):
    def test_unqualified_legacy_installer_has_no_execution_path(self):
        for args in ([], ["--dry-run"], ["--triggers-only"]):
            with self.assertRaisesMessage(CommandError, "HOLD_INDEPENDENT_FINANCIAL_ACL_NOT_QUALIFIED"):
                call_command("ledger_install_guards", *args, stdout=StringIO())


@skipUnless(IS_PG, "native PostgreSQL restricted authority required")
class Recovery28ERestrictedTests(TransferFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.schema = "r28e_" + uuid.uuid4().hex[:12]
        self.roles = {k: self.schema+"_"+k for k in ("owner","source","destination","app","issuer")}
        self.passwords = {k: token_hex(24) for k in self.roles if k != "owner"}
        self.tables = {
            LEDGER_ALIAS: [transfer.A,transfer.R,transfer.X,transfer.I,transfer.INTENT,rollback.ROLLBACK]
                         + ["public."+t for t in transfer.PROVIDER_TABLES],
            "default": [transfer.A,transfer.R,transfer.X,transfer.I,transfer.RECEIPT],
        }
        with connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute(f"CREATE TABLE {rollback.ROLLBACK} (transfer_id uuid PRIMARY KEY, "
                        "digest text NOT NULL CHECK(length(digest)=64), payload jsonb NOT NULL, "
                        "amount_micro bigint NOT NULL CHECK(amount_micro>=0))")
        self.addCleanup(self.drop_journal, LEDGER_ALIAS, rollback.ROLLBACK)
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            for kind, role in self.roles.items():
                flags = "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT"
                if kind == "owner":
                    cur.execute(f"CREATE ROLE {role} {flags} NOLOGIN")
                else:
                    cur.execute(f"CREATE ROLE {role} {flags} LOGIN PASSWORD %s", [self.passwords[kind]])
        self.addCleanup(self.drop_roles)
        self.ids = {}
        for alias, expected, kind in ((LEDGER_ALIAS,transfer.SOURCE_DB,"source"),
                                      ("default",transfer.DEST_DB,"destination")):
            with closing(transfer.connect(self.cfg[alias],expected)) as conn:
                with conn:
                    self.ids[kind] = transfer.identity(conn,expected)
            self.install(alias, kind)
            self.addCleanup(self.restore_database, alias)

    def install(self, alias, kind):
        r, s = self.roles, self.schema
        actor = r[kind]
        with transaction.atomic(using=alias), connections[alias].cursor() as cur:
            for table in self.tables[alias]:
                cur.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid=%s::regclass",[table])
                self.assertEqual(cur.fetchone()[0],"vorneq")
                cur.execute(f"ALTER TABLE {table} OWNER TO {r['owner']}")
                cur.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC")
                cur.execute(f"GRANT SELECT ON TABLE {table} TO {actor},{r['app']}")
            cur.execute(f"CREATE SCHEMA {s} AUTHORIZATION {r['owner']}")
            cur.execute(f"REVOKE ALL ON SCHEMA {s} FROM PUBLIC")
            cur.execute(f"GRANT USAGE ON SCHEMA {s} TO {actor},{r['issuer']}")
            # Only the NOLOGIN owner can acquire the stronger complete-scope lock.
            tables = ",".join(self.tables[alias])
            cur.execute(f"CREATE FUNCTION {s}.lock_scope() RETURNS void LANGUAGE plpgsql "
                        "SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN "
                        f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE; END; $$")
            cur.execute(f"ALTER FUNCTION {s}.lock_scope() OWNER TO {r['owner']}")
            cur.execute(f"REVOKE ALL ON FUNCTION {s}.lock_scope() FROM PUBLIC")
            cur.execute(f"GRANT EXECUTE ON FUNCTION {s}.lock_scope() TO {actor}")
            cur.execute(f"GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO {actor}")
            if kind == "source":
                cur.execute(f"CREATE TABLE {s}.admission (grant_id uuid PRIMARY KEY, operation text NOT NULL "
                            "CHECK(operation IN ('transfer','rollback')),request jsonb NOT NULL,"
                            "databases jsonb NOT NULL,source_role text NOT NULL,destination_role text NOT NULL,"
                            "expires_at timestamptz NOT NULL)")
                cur.execute(f"ALTER TABLE {s}.admission OWNER TO {r['owner']}")
                cur.execute(f"REVOKE ALL ON TABLE {s}.admission FROM PUBLIC")
                cur.execute(f"GRANT INSERT ON {s}.admission TO {r['issuer']}")
                cur.execute(f"GRANT SELECT ON {s}.admission TO {actor}")
                cur.execute(f"GRANT UPDATE(consumed_before_micro) ON {transfer.A} TO {actor}")
                cur.execute(f"GRANT INSERT ON {transfer.X},{transfer.INTENT},{rollback.ROLLBACK} TO {actor}")
                cur.execute(f"GRANT UPDATE(state) ON {transfer.INTENT} TO {actor}")
                sequence_table = transfer.X
            else:
                cur.execute(f"GRANT INSERT ON {transfer.A},{transfer.R},{transfer.RECEIPT} TO {actor}")
                # PostgreSQL SELECT FOR UPDATE requires UPDATE on at least one column.
                cur.execute(f"GRANT UPDATE(updated_at) ON {transfer.A} TO {actor}")
                sequence_table = transfer.A
            cur.execute("SELECT pg_get_serial_sequence(%s,'id')",[sequence_table])
            sequence = cur.fetchone()[0]
            self.assertIsNotNone(sequence)
            # Sequence name is obtained from the known disposable table, not a caller.
            self.assertRegex(sequence,r"^(public\.)?ai_ledger_[a-z0-9_]+$")
            cur.execute(f"GRANT USAGE ON SEQUENCE {sequence} TO {actor}")

    def restore_database(self, alias):
        with transaction.atomic(using=alias), connections[alias].cursor() as cur:
            cur.execute(f"DROP SCHEMA {self.schema} CASCADE")
            for table in self.tables[alias]:
                cur.execute(f"ALTER TABLE {table} OWNER TO vorneq")
            for role in self.roles.values():
                cur.execute(f"DROP OWNED BY {role}")

    def drop_roles(self):
        with transaction.atomic(using=LEDGER_ALIAS), connections[LEDGER_ALIAS].cursor() as cur:
            for role in self.roles.values():
                cur.execute(f"DROP ROLE {role}")
            cur.execute("SELECT count(*) FROM pg_roles WHERE rolname=ANY(%s)",[list(self.roles.values())])
            self.assertEqual(cur.fetchone()[0],0)

    def open(self, alias, kind):
        cfg = self.cfg[alias]
        conn = psycopg2.connect(host="postgres",port=5432,dbname=cfg["NAME"],
                                user=self.roles[kind],password=self.passwords[kind],connect_timeout=5,
                                options="-c statement_timeout=5000 -c lock_timeout=3000 -c timezone=UTC")
        return conn

    def issue(self, operation, request, expired=False):
        grant = str(uuid.uuid4())
        with closing(self.open(LEDGER_ALIAS,"issuer")) as conn:
            with conn:
                transfer.query(conn,f"INSERT INTO {self.schema}.admission VALUES (%s,%s,%s,%s,%s,%s,%s)",
                               [grant,operation,Json(request),Json(self.ids),self.roles["source"],
                                self.roles["destination"],datetime.now(timezone.utc)+
                                timedelta(seconds=-1 if expired else 120)])
        return grant

    @contextmanager
    def authority(self, grant, operation, request):
        transfer.process_guard()
        backend = RestrictedBackend(self.roles,self.schema,self.ids,grant,operation)
        with closing(self.open(LEDGER_ALIAS,"source")) as src, closing(self.open("default","destination")) as dst:
            yield src,dst,backend

    def deny(self, conn, sql):
        try:
            with self.assertRaises(psycopg2.Error) as err, conn.cursor() as cur:
                cur.execute(sql)
            self.assertEqual(err.exception.pgcode,"42501")
        finally:
            conn.rollback()

    def check_roles(self):
        for alias in self.tables:
            with connections[alias].cursor() as cur:
                for kind in ("app","issuer","source","destination"):
                    role = self.roles[kind]
                    cur.execute("SELECT rolsuper,rolcreaterole,rolcreatedb,rolreplication,rolbypassrls,"
                                "pg_has_role(%s,%s,'MEMBER'),has_schema_privilege(%s,'public','CREATE') "
                                "FROM pg_roles WHERE rolname=%s",
                                [role,self.roles["owner"],role,role])
                    self.assertEqual(cur.fetchone(),(False,)*7)
                    for other in self.roles:
                        if other != kind:
                            cur.execute("SELECT pg_has_role(%s,%s,'MEMBER')", [role,self.roles[other]])
                            self.assertFalse(cur.fetchone()[0], (kind,other))
                    for table in self.tables[alias]:
                        cur.execute("SELECT pg_get_userbyid(relowner),"
                                    "has_table_privilege(%s,oid,'DELETE'),"
                                    "has_table_privilege(%s,oid,'TRUNCATE') "
                                    "FROM pg_class WHERE oid=%s::regclass",[role,role,table])
                        self.assertEqual(cur.fetchone(),(self.roles["owner"],False,False))

    def copy_with(self, grant):
        with patch.object(CopyCommand,"durable_authority",
                          side_effect=lambda request:self.authority(grant,"transfer",request)):
            out=StringIO()
            args=["--confirm","--environment","production","--source-ledger-id",self.request["source"],
                  "--ledger-id",self.request["destination"],"--allowance-micro",str(self.request["allowance"]),
                  "--transfer-id",self.request["transfer"]]
            with patch.object(router,"LEDGER_ALIAS","default"):
                call_command("ledger_copy_to_local",*args,stdout=out)
            return out.getvalue().strip()

    def rollback_with(self, grant):
        out=StringIO()
        with patch.object(RollbackCommand,"durable_authority",
                          side_effect=lambda request:self.authority(grant,"rollback",request)):
            with patch.object(router,"LEDGER_ALIAS","default"):
                call_command("ledger_rollback_to_shared","--confirm","--environment","production",
                             "--source-ledger-id",self.request["source"],"--local-ledger-id",
                             self.request["destination"],"--cutover-id","r28e",
                             "--transfer-id",self.request["transfer"],stdout=out)
        return out.getvalue().strip()

    def test_restricted_command_transfer_and_rollback(self):
        self.check_roles()
        grant=self.issue("transfer",self.request)
        result=self.copy_with(grant)
        self.assertRegex(result,r"^LEDGER_TRANSFER_COMPLETED_FROZEN [0-9a-f]{64}$")
        self.assertEqual(self.copy_with(grant),result)
        self.assert_shape("completed",True)
        # Controlled fixture represents a prior separately authorized posting.
        a=BudgetAccount.objects.using("default").get()
        BudgetReservation.objects.using("default").create(
            id=uuid.uuid4(),account=a,environment="production",service_id="fixture",git_sha=h.SHA,
            actor_id=7,reserved_micro=123,observed_micro=123,status="finalized",outcome="fixture")
        BudgetAccount.objects.using("default").filter(pk=a.pk).update(finalized_micro=F("finalized_micro")+123)
        request={k:v for k,v in self.request.items() if k!="allowance"}
        grant=self.issue("rollback",request)
        self.assertIn('"state": "booked"',self.rollback_with(grant))
        self.assertIn('"state": "already_booked"',self.rollback_with(grant))
        self.src.refresh_from_db(using=LEDGER_ALIAS)
        self.assertEqual(self.src.consumed_before_micro,123)
        self.assertTrue(self.src.emergency_stop)
        self.assertTrue(BudgetAccount.objects.using("default").get().emergency_stop)
        self.assertEqual(ExternalUsageRecord.objects.using(LEDGER_ALIAS).count(),2)

    def test_missing_expired_and_mismatched_admissions_hold(self):
        for grant,reason in (
            (str(uuid.uuid4()),"AUTHORITY_GRANT_MISSING"),
            (self.issue("transfer",self.request,expired=True),"AUTHORITY_GRANT_EXPIRED"),
            (self.issue("transfer",{**self.request,"allowance":5001}),"AUTHORITY_GRANT_BINDING"),
            (self.issue("rollback",self.request),"AUTHORITY_GRANT_BINDING")):
            with self.subTest(reason=reason):
                with self.assertRaisesMessage(CommandError,reason):
                    self.copy_with(grant)
                self.assert_shape(None,False)

    def test_application_issuer_and_cross_database_mutations_denied(self):
        self.check_roles()
        for alias,tables in self.tables.items():
            foreign="destination" if alias==LEDGER_ALIAS else "source"
            for kind in ("app","issuer",foreign):
                with closing(self.open(alias,kind)) as conn:
                    for table in tables:
                        for sql in (f"INSERT INTO {table} DEFAULT VALUES",f"DELETE FROM {table} WHERE false",
                                    f"TRUNCATE {table}",f"UPDATE {table} SET "
                                    + ("state=state" if table==transfer.INTENT else
                                       "digest=digest" if table in (transfer.RECEIPT,rollback.ROLLBACK) else
                                       "id=id")+" WHERE false"):
                            self.deny(conn,sql)
                    self.deny(conn,f"SET ROLE {self.roles['owner']}")
                    self.deny(conn,f"SELECT {self.schema}.lock_scope()")
        with closing(self.open(LEDGER_ALIAS,"source")) as src:
            self.deny(src,f"UPDATE {transfer.A} SET emergency_stop=false")
            self.deny(src,f"UPDATE {transfer.R} SET observed_micro=0")
            self.deny(src,f"INSERT INTO {self.schema}.admission DEFAULT VALUES")
        with closing(self.open("default","destination")) as dst:
            self.deny(dst,f"UPDATE {transfer.A} SET emergency_stop=false")
            self.deny(dst,f"UPDATE {transfer.R} SET observed_micro=0")
            self.deny(dst,f"UPDATE {transfer.RECEIPT} SET digest='x'")
        self.assert_shape(None,False)
