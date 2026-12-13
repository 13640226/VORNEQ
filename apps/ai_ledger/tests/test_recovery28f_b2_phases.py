"""B2 native financial phases; disposable test-only, trusted issuer.

Separate per-database SQL boundaries. Cross-DB observations are supplied by
the trusted fixture issuer, not independently signed. No operational adapter.
"""
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from secrets import token_hex
from unittest import skipUnless

import psycopg2
from psycopg2.extras import Json
from django.db import connections, transaction
from django.db.models import F
from django.test import TransactionTestCase

from apps.ai_ledger.models import BudgetAccount, BudgetReservation
from apps.ai_ledger.tests import recovery28c_transfer_lab as t
from apps.ai_ledger.tests import recovery28d_rollback_lab as rb
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS
from apps.ai_ledger.tests.test_recovery28c_transfer import TransferFixture


class PhaseBoundary:
    def __init__(self, case, side):
        self.case, self.side = case, side
        self.alias = LEDGER_ALIAS if side == "source" else "default"
        self.db = t.SOURCE_DB if side == "source" else t.DEST_DB
        self.s = "r28fb2_" + uuid.uuid4().hex[:12]
        self.roles = {k: self.s+"_"+k for k in ("owner","writer","issuer","observer")}
        self.passwords = {k: token_hex(24) for k in self.roles if k != "owner"}
        self.tables = [t.A,t.R,t.X,t.I]
        self.tables += ([t.INTENT,rb.ROLLBACK] + ["public."+n for n in t.PROVIDER_TABLES]
                        if side == "source" else [t.RECEIPT])
        self.seqs = []
        self.install()
        case.addCleanup(self.cleanup)

    def install(self):
        s, roles = self.s, self.roles
        owner = roles["owner"]
        actors = ",".join(roles[k] for k in ("writer","issuer","observer"))
        with transaction.atomic(using=self.alias), connections[self.alias].cursor() as q:
            for k, role in roles.items():
                flags = "NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"
                q.execute(f"CREATE ROLE {role} {flags} " +
                          ("NOLOGIN" if k == "owner" else "LOGIN PASSWORD %s"),
                          [] if k == "owner" else [self.passwords[k]])
            for table in self.tables:
                q.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid=%s::regclass",[table])
                self.case.assertEqual(q.fetchone()[0],"vorneq")
                q.execute(f"ALTER TABLE {table} OWNER TO {owner}")
                q.execute(f"REVOKE ALL ON TABLE {table} FROM PUBLIC,{actors}")
            for table in (t.A,t.X):
                q.execute("SELECT pg_get_serial_sequence(%s,'id')",[table])
                seq=q.fetchone()[0]
                self.case.assertRegex(seq,r"^(public\.)?ai_ledger_[a-z0-9_]+$")
                self.seqs.append(seq)
                q.execute(f"REVOKE ALL ON SEQUENCE {seq} FROM PUBLIC,{actors}")
            q.execute(f"CREATE SCHEMA {s} AUTHORIZATION {owner}")
            q.execute(f"REVOKE ALL ON SCHEMA {s} FROM PUBLIC,{actors}")
            q.execute(f"GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO {owner}")
            q.execute(f"SET LOCAL ROLE {owner}")
            q.execute(f"""CREATE TABLE {s}.pin (ids jsonb NOT NULL);
              CREATE TABLE {s}.admission (
                grant_id uuid PRIMARY KEY, attempt uuid UNIQUE NOT NULL, nonce uuid UNIQUE NOT NULL,
                operation text UNIQUE NOT NULL, body jsonb NOT NULL, before_state jsonb NOT NULL,
                pid integer NOT NULL, xid text NOT NULL, expiry timestamptz NOT NULL,
                receipt jsonb, CHECK(operation IN ('copy','ack','rollback'))
              );""")
            q.execute(f"INSERT INTO {s}.pin VALUES (%s)",[Json(self.case.ids)])
            parts=[]
            for i,table in enumerate(self.tables):
                key="transfer_id" if table in (t.INTENT,t.RECEIPT,rb.ROLLBACK) else "id"
                parts.append(f"'t{i}',(SELECT coalesce(jsonb_agg(to_jsonb(z) ORDER BY z.{key}),'[]'::jsonb) FROM {table} z)")
            q.execute(f"""CREATE FUNCTION {s}.snapshot() RETURNS jsonb
              LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
              SELECT jsonb_build_object({','.join(parts)}) $$;
              CREATE FUNCTION {s}.inspect() RETURNS jsonb LANGUAGE sql SECURITY DEFINER
              SET search_path=pg_catalog,pg_temp AS $$
              SELECT coalesce(jsonb_agg(to_jsonb(z) ORDER BY operation),'[]'::jsonb)
                FROM {s}.admission z $$;
              CREATE FUNCTION {s}.lock_scope() RETURNS void LANGUAGE plpgsql
              SET search_path=pg_catalog,pg_temp AS $$ BEGIN
                LOCK TABLE {','.join(self.tables)},{s}.admission IN SHARE ROW EXCLUSIVE MODE;
              END $$;
              CREATE FUNCTION {s}.check_db() RETURNS void LANGUAGE plpgsql
              SET search_path=pg_catalog,pg_temp AS $$ BEGIN
                IF jsonb_build_object('database',current_database(),'oid',
                   (SELECT oid::text FROM pg_database WHERE datname=current_database()),
                   'cluster',(SELECT system_identifier::text FROM pg_control_system()))
                   IS DISTINCT FROM (SELECT ids->'{self.side}' FROM {s}.pin)
                   OR current_setting('fsync') <> 'on'
                   OR current_setting('synchronous_commit') <> 'on'
                   OR pg_is_in_recovery() THEN
                  RAISE EXCEPTION 'DB_IDENTITY_OR_DURABILITY' USING ERRCODE='42501';
                END IF;
              END $$;
              CREATE FUNCTION {s}.ts(v timestamptz) RETURNS text LANGUAGE sql
              STABLE SET search_path=pg_catalog,pg_temp AS $$
                SELECT CASE WHEN v IS NULL THEN NULL
                 WHEN extract(microseconds FROM v)::bigint % 1000000=0
                 THEN to_char(v AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS')||'+00:00'
                 ELSE to_char(v AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS.US')||'+00:00' END $$;
              CREATE FUNCTION {s}.history(pk bigint) RETURNS jsonb LANGUAGE sql
              SET search_path=pg_catalog,pg_temp AS $$
              SELECT coalesce(jsonb_agg(jsonb_build_array(z.id,z.environment,z.service_id,
                z.git_sha,z.actor_id,z.reserved_micro,z.observed_micro,z.input_tokens,
                z.output_tokens,z.status,z.outcome,{s}.ts(z.created_at),{s}.ts(z.settled_at))
                ORDER BY z.id),'[]'::jsonb) FROM {t.R} z WHERE account_id=pk $$;
              CREATE FUNCTION {s}.policy(p jsonb) RETURNS jsonb LANGUAGE sql
              SET search_path=pg_catalog,pg_temp AS $$
              SELECT (p->'account') || jsonb_build_object(
                'ledger_id',p->'request'->'destination','total_allowance_micro',p->'request'->'allowance',
                'safety_reserve_micro',0,'consumed_before_micro',0,'reserved_micro',0,
                'uncertain_micro',0,'emergency_stop',true,'allowed_environments','production') $$;
              """)
            self.install_mutation(q)
            allowed="'copy'" if self.side=="destination" else "'ack','rollback'"
            q.execute(f"""CREATE FUNCTION {s}.issue(g uuid,a uuid,n uuid,o text,b jsonb,
              before_state jsonb,pid integer,xid text,ex timestamptz) RETURNS boolean
              LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$ BEGIN
                IF session_user <> '{roles["issuer"]}' THEN
                  RAISE EXCEPTION 'ISSUER_DENIED' USING ERRCODE='42501'; END IF;
                PERFORM {s}.check_db(); PERFORM {s}.lock_scope();
                IF g IS NULL OR a IS NULL OR n IS NULL OR o IS NULL OR o NOT IN ({allowed})
                   OR b IS NULL OR octet_length(b::text)>1048576 OR pid IS NULL OR pid<=0
                   OR xid IS NULL OR xid !~ '^[0-9]+$' OR ex IS NULL OR ex<=clock_timestamp()
                   OR ex>clock_timestamp()+interval '120 seconds'
                   OR before_state IS DISTINCT FROM {s}.snapshot()
                   OR EXISTS(SELECT 1 FROM {s}.admission WHERE receipt IS NULL OR operation=o)
                THEN RAISE EXCEPTION 'ISSUE_DENIED' USING ERRCODE='42501'; END IF;
                INSERT INTO {s}.admission VALUES(g,a,n,o,b,before_state,pid,xid,ex,NULL);
                RETURN true;
              END $$;
              CREATE FUNCTION {s}.apply(g uuid,a uuid,n uuid,o text,b jsonb) RETURNS jsonb
              LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
              DECLARE v {s}.admission%ROWTYPE; result jsonb;
              BEGIN
                IF session_user <> '{roles["writer"]}' THEN
                  RAISE EXCEPTION 'WRITER_DENIED' USING ERRCODE='42501'; END IF;
                PERFORM {s}.check_db(); PERFORM {s}.lock_scope();
                SELECT * INTO v FROM {s}.admission WHERE grant_id=g FOR UPDATE;
                IF NOT FOUND OR v.receipt IS NOT NULL OR v.attempt IS DISTINCT FROM a
                   OR v.nonce IS DISTINCT FROM n OR v.operation IS DISTINCT FROM o
                   OR v.body IS DISTINCT FROM b OR v.pid IS DISTINCT FROM pg_backend_pid()
                   OR v.xid IS DISTINCT FROM pg_current_xact_id()::text
                   OR v.expiry<=clock_timestamp() OR v.before_state IS DISTINCT FROM {s}.snapshot()
                THEN RAISE EXCEPTION 'ADMISSION_DENIED' USING ERRCODE='42501'; END IF;
                PERFORM {s}.mutate(o,b);
                result:=jsonb_build_object('grant',g,'attempt',a,'nonce',n,'operation',o,
                    'body',b,'before',v.before_state,'after',{s}.snapshot());
                UPDATE {s}.admission SET receipt=result WHERE grant_id=g;
                RETURN result;
              END $$;""")
            q.execute("RESET ROLE")
            q.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA {s} FROM PUBLIC,{actors}")
            q.execute(f"REVOKE ALL ON ALL FUNCTIONS IN SCHEMA {s} FROM PUBLIC,{actors}")
            q.execute(f"GRANT USAGE ON SCHEMA {s} TO {actors}")
            q.execute(f"GRANT EXECUTE ON FUNCTION {s}.issue(uuid,uuid,uuid,text,jsonb,jsonb,integer,text,timestamptz) TO {roles['issuer']}")
            q.execute(f"GRANT EXECUTE ON FUNCTION {s}.apply(uuid,uuid,uuid,text,jsonb) TO {roles['writer']}")
            q.execute(f"GRANT EXECUTE ON FUNCTION {s}.snapshot(),{s}.inspect() TO {roles['observer']}")

    def install_mutation(self,q):
        s=self.s
        # The source bytes and remote state are issuer-attested LAB inputs.
        # SQL independently verifies local state, payload semantics, and cap.
        if self.side=="destination":
            cols=",".join(t.ACCOUNT_FIELDS)
            vals=",".join("a."+f for f in t.ACCOUNT_FIELDS)
            body=f"""
              IF o IS DISTINCT FROM 'copy' OR EXISTS(SELECT 1 FROM {t.A})
                 OR EXISTS(SELECT 1 FROM {t.R}) OR EXISTS(SELECT 1 FROM {t.X})
                 OR EXISTS(SELECT 1 FROM {t.I}) OR EXISTS(SELECT 1 FROM {t.RECEIPT})
              THEN RAISE EXCEPTION 'DESTINATION_COLLISION' USING ERRCODE='42501'; END IF;
              IF NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p->'rows') AS item(row_value)
                            WHERE jsonb_array_length(item.row_value)<>13)
                 AND (SELECT count(*) FROM jsonb_array_elements(p->'rows')) =
                     (SELECT count(DISTINCT item.row_value->>0)
                        FROM jsonb_array_elements(p->'rows') AS item(row_value))
              THEN NULL; ELSE RAISE EXCEPTION 'ROW_SHAPE' USING ERRCODE='42501'; END IF;
              pol:={s}.policy(p);
              INSERT INTO {t.A} ({cols},updated_at)
                SELECT {vals},clock_timestamp()
                FROM jsonb_populate_record(NULL::{t.A},pol) a RETURNING id INTO pk;
              FOR z IN SELECT value FROM jsonb_array_elements(p->'rows') LOOP
                INSERT INTO {t.R} ({','.join(t.ROW_FIELDS)},account_id) VALUES(
                    (z->>0)::uuid,z->>1,z->>2,z->>3,(z->>4)::bigint,(z->>5)::bigint,
                    (z->>6)::bigint,(z->>7)::integer,(z->>8)::integer,z->>9,z->>10,
                    (z->>11)::timestamptz,(z->>12)::timestamptz,pk);
              END LOOP;
              IF {s}.history(pk) IS DISTINCT FROM p->'rows' THEN
                RAISE EXCEPTION 'DESTINATION_HISTORY' USING ERRCODE='42501'; END IF;
              INSERT INTO {t.RECEIPT}(transfer_id,digest,destination_ledger)
                VALUES((req->>'transfer')::uuid,seal,(req->>'destination')::uuid);
            """
        else:
            body=f"""
              SELECT * INTO acc FROM {t.A} WHERE ledger_id=(req->>'source')::uuid FOR UPDATE;
              IF NOT FOUND OR (SELECT count(*) FROM {t.A})<>1
                 OR acc.id IS DISTINCT FROM (p->>'source_pk')::bigint
                 OR (to_jsonb(acc)-'id'-'updated_at') IS DISTINCT FROM p->'account'
                 OR {s}.history(acc.id) IS DISTINCT FROM p->'rows'
                 OR (SELECT count(*) FROM {t.R})<>jsonb_array_length(p->'rows')
                 OR (SELECT count(*) FROM {t.INTENT})<>1
                 OR (SELECT count(*) FROM {t.X})<>1
                 OR NOT EXISTS(SELECT 1 FROM {t.X} WHERE account_id=acc.id
                    AND note='allocation:production:'||(req->>'destination')
                    AND amount_micro=(req->>'allowance')::bigint)
                 OR EXISTS(SELECT 1 FROM {t.I})
                 OR EXISTS(SELECT 1 FROM public.ai_ledger_providertariff)
                 OR EXISTS(SELECT 1 FROM public.ai_ledger_providerbudgetaccount)
                 OR EXISTS(SELECT 1 FROM public.ai_ledger_providerboundreservation)
                 OR NOT EXISTS(SELECT 1 FROM {t.INTENT} WHERE transfer_id=(req->>'transfer')::uuid
                    AND source_ledger=acc.ledger_id AND destination_ledger=(req->>'destination')::uuid
                    AND environment='production' AND payload=p AND digest=seal
                    AND state=CASE o WHEN 'ack' THEN 'prepared' ELSE 'completed' END)
                 OR EXISTS(SELECT 1 FROM {rb.ROLLBACK})
              THEN RAISE EXCEPTION 'SOURCE_BINDING' USING ERRCODE='42501'; END IF;
              pol:={s}.policy(p);
              remote:=b->'remote';
              IF remote->'receipt' IS DISTINCT FROM jsonb_build_array(req->'transfer',seal,req->'destination')
                 OR jsonb_typeof(remote->'rows') IS DISTINCT FROM 'array'
                 OR jsonb_typeof(remote->'policy') IS DISTINCT FROM 'object'
              THEN RAISE EXCEPTION 'REMOTE_EVIDENCE_BINDING' USING ERRCODE='42501'; END IF;
              IF o='ack' THEN
                IF remote->'policy' IS DISTINCT FROM pol OR remote->'rows' IS DISTINCT FROM p->'rows'
                THEN RAISE EXCEPTION 'ACK_EVIDENCE' USING ERRCODE='42501'; END IF;
                UPDATE {t.INTENT} SET state='completed' WHERE transfer_id=(req->>'transfer')::uuid;
              ELSIF o='rollback' THEN
                IF NOT EXISTS(SELECT 1 FROM {s}.admission WHERE operation='ack' AND receipt IS NOT NULL)
                THEN RAISE EXCEPTION 'ACK_REQUIRED' USING ERRCODE='42501'; END IF;
                IF ((remote->'policy') - 'finalized_micro'::text) IS DISTINCT FROM (pol - 'finalized_micro'::text)
                   OR EXISTS(SELECT 1 FROM jsonb_array_elements(p->'rows') old
                      WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(remote->'rows') cur WHERE cur=old))
                   OR (SELECT count(*) FROM jsonb_array_elements(remote->'rows')) <>
                      (SELECT count(DISTINCT cur->>0) FROM jsonb_array_elements(remote->'rows') cur)
                   OR EXISTS(SELECT 1 FROM jsonb_array_elements(remote->'rows') cur
                      WHERE jsonb_array_length(cur)<>13 OR cur->>1 IS DISTINCT FROM 'production'
                        OR cur->>9 IS DISTINCT FROM 'finalized'
                        OR jsonb_typeof(cur->6) IS DISTINCT FROM 'number'
                        OR jsonb_typeof(cur->5) IS DISTINCT FROM 'number'
                        OR (cur->>6)::numeric<0 OR (cur->>5)::numeric<=0
                        OR (cur->>6)::numeric>(cur->>5)::numeric
                        OR (cur->>6)::numeric<>trunc((cur->>6)::numeric))
                THEN RAISE EXCEPTION 'ROLLBACK_HISTORY' USING ERRCODE='42501'; END IF;
                SELECT coalesce(jsonb_agg(cur ORDER BY (cur->>0)::uuid),'[]'::jsonb),
                       coalesce(sum((cur->>6)::numeric),0) INTO new_rows,amount
                  FROM jsonb_array_elements(remote->'rows') cur
                  WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p->'rows') old WHERE old->>0=cur->>0);
                IF (remote->'policy'->>'finalized_micro')::numeric IS DISTINCT FROM acc.finalized_micro::numeric+amount
                   OR amount> (req->>'allowance')::numeric-acc.finalized_micro::numeric
                   OR acc.finalized_micro::numeric+amount>acc.total_allowance_micro::numeric-acc.safety_reserve_micro::numeric
                THEN RAISE EXCEPTION 'ROLLBACK_CAP' USING ERRCODE='42501'; END IF;
                plan:=jsonb_build_object('request',req - 'allowance'::text,'databases',p->'databases',
                    'source_pk',acc.id,'transfer_digest',seal,'destination_policy',remote->'policy',
                    'new_rows',new_rows,'amount_micro',amount);
                IF (b->>'plan_text')::jsonb IS DISTINCT FROM plan
                THEN RAISE EXCEPTION 'ROLLBACK_PLAN' USING ERRCODE='42501'; END IF;
                IF amount>0 THEN
                  INSERT INTO {t.X}(account_id,note,amount_micro,recorded_at)
                    VALUES(acc.id,'rollback:production:'||(req->>'destination'),amount::bigint,clock_timestamp());
                  UPDATE {t.A} SET consumed_before_micro=amount::bigint WHERE id=acc.id;
                END IF;
                INSERT INTO {rb.ROLLBACK}(transfer_id,digest,payload,amount_micro)
                  VALUES((req->>'transfer')::uuid,
                    encode(sha256(convert_to('vorneq-r28d-rollback-v1:'||(b->>'plan_text'),'UTF8')),'hex'),plan,amount::bigint);
              ELSE RAISE EXCEPTION 'OPERATION_DENIED' USING ERRCODE='42501'; END IF;
            """
        q.execute(f"""CREATE FUNCTION {s}.mutate(o text,b jsonb) RETURNS void
          LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
          DECLARE p jsonb; req jsonb; seal text; pol jsonb; pk bigint; z jsonb;
            acc {t.A}%ROWTYPE; remote jsonb; new_rows jsonb; amount numeric; plan jsonb;
          BEGIN
            p:=(b->>'payload_text')::jsonb; req:=p->'request';
            seal:=encode(sha256(convert_to('vorneq-r28c-intent-v1:'||(b->>'payload_text'),'UTF8')),'hex');
            IF jsonb_typeof(p) IS DISTINCT FROM 'object' OR jsonb_typeof(req) IS DISTINCT FROM 'object'
               OR p->'databases' IS DISTINCT FROM (SELECT ids FROM {s}.pin)
               OR seal IS DISTINCT FROM b->>'source_digest'
               OR req->>'environment' IS DISTINCT FROM 'production'
               OR jsonb_typeof(req->'allowance') IS DISTINCT FROM 'number'
               OR req->>'allowance' !~ '^[1-9][0-9]{{0,18}}$'
               OR req->>'transfer' IS NULL OR req->>'source' IS NULL OR req->>'destination' IS NULL
               OR (req->>'transfer')::uuid::text IS DISTINCT FROM req->>'transfer'
               OR (req->>'source')::uuid::text IS DISTINCT FROM req->>'source'
               OR (req->>'destination')::uuid::text IS DISTINCT FROM req->>'destination'
               OR req->>'source'=req->>'destination'
               OR jsonb_typeof(p->'rows') IS DISTINCT FROM 'array'
               OR jsonb_typeof(p->'account') IS DISTINCT FROM 'object'
               OR p->'account'->>'currency' IS DISTINCT FROM 'USD'
               OR jsonb_typeof(p->'account'->'total_allowance_micro') IS DISTINCT FROM 'number'
               OR jsonb_typeof(p->'account'->'safety_reserve_micro') IS DISTINCT FROM 'number'
               OR (p->'account'->>'total_allowance_micro') !~ '^[1-9][0-9]{{0,18}}$'
               OR (p->'account'->>'safety_reserve_micro') !~ '^(0|[1-9][0-9]{{0,18}})$'
               OR (p->'account'->>'total_allowance_micro')::numeric>9223372036854775807
               OR (req->>'allowance')::numeric>9223372036854775807
               OR p->'account'->'emergency_stop' IS DISTINCT FROM 'true'::jsonb
               OR p->'account'->>'allowed_environments' IS DISTINCT FROM ''
               OR p->'account'->'reserved_micro' IS DISTINCT FROM '0'::jsonb
               OR p->'account'->'uncertain_micro' IS DISTINCT FROM '0'::jsonb
               OR p->'account'->'consumed_before_micro' IS DISTINCT FROM '0'::jsonb
               OR p->'account'->>'ledger_id' IS DISTINCT FROM req->>'source'
               OR EXISTS(SELECT 1 FROM jsonb_array_elements(p->'rows') x
                    WHERE jsonb_array_length(x)<>13 OR x->>1 IS DISTINCT FROM 'production'
                      OR x->>9 IS DISTINCT FROM 'finalized'
                      OR jsonb_typeof(x->6) IS DISTINCT FROM 'number'
                      OR jsonb_typeof(x->5) IS DISTINCT FROM 'number'
                      OR (x->>6)::numeric<0 OR (x->>5)::numeric<=0
                      OR (x->>6)::numeric>(x->>5)::numeric
                      OR (x->>6)::numeric<>trunc((x->>6)::numeric))
               OR (SELECT coalesce(sum((x->>6)::numeric),0) FROM jsonb_array_elements(p->'rows') x)
                    IS DISTINCT FROM (p->'account'->>'finalized_micro')::numeric
               OR (req->>'allowance')::numeric < (p->'account'->>'finalized_micro')::numeric
               OR (req->>'allowance')::numeric > (p->'account'->>'total_allowance_micro')::numeric
                                                -(p->'account'->>'safety_reserve_micro')::numeric
            THEN RAISE EXCEPTION 'TRANSFER_PAYLOAD' USING ERRCODE='42501'; END IF;
            {body}
          END $$;""")

    def cleanup(self):
        with transaction.atomic(using=self.alias), connections[self.alias].cursor() as q:
            q.execute(f"DROP SCHEMA {self.s} CASCADE")
            for table in self.tables:
                q.execute(f"ALTER TABLE {table} OWNER TO vorneq")
            for role in self.roles.values():
                q.execute(f"DROP OWNED BY {role}")
                q.execute(f"DROP ROLE {role}")

    def open(self,kind):
        return psycopg2.connect(host="postgres",port=5432,dbname=self.db,
            user=self.roles[kind],password=self.passwords[kind],connect_timeout=5,
            options="-c statement_timeout=12000 -c lock_timeout=8000 -c timezone=UTC")

    def read(self,name):
        with closing(self.open("observer")) as c,c:
            return t.scalar(c,f"SELECT {self.s}.{name}()")

    def grant(self,writer,op,body):
        pid,xid=t.query(writer,"SELECT pg_backend_pid(),pg_current_xact_id()::text")[0]
        g,a,n=(str(uuid.uuid4()) for _ in range(3))
        with closing(self.open("issuer")) as c,c:
            self.case.assertTrue(t.scalar(c,f"SELECT {self.s}.issue(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [g,a,n,op,Json(body),Json(self.read("snapshot")),pid,xid,
                 datetime.now(timezone.utc)+timedelta(seconds=90)]))
        return g,a,n,op,body

    def apply(self,writer,grant):
        g,a,n,op,body=grant
        return t.scalar(writer,f"SELECT {self.s}.apply(%s,%s,%s,%s,%s)",[g,a,n,op,Json(body)])

    def execute(self,op,body):
        with closing(self.open("writer")) as c:
            grant=self.grant(c,op,body)
            receipt=self.apply(c,grant)
            c.commit()
            self.case.assertEqual(receipt["after"],self.read("snapshot"))
            with self.case.assertRaises(psycopg2.Error) as err:
                self.apply(c,grant)
            self.case.assertEqual(err.exception.pgcode,"42501")
            c.rollback()
            return receipt


@skipUnless(IS_PG,"native PostgreSQL phase admission required")
class Recovery28FB2Tests(TransferFixture,TransactionTestCase):
    def setUp(self):
        super().setUp()
        with connections[LEDGER_ALIAS].cursor() as q:
            q.execute(f"CREATE TABLE {rb.ROLLBACK} (transfer_id uuid PRIMARY KEY,"
                      "digest text NOT NULL CHECK(length(digest)=64),payload jsonb NOT NULL,"
                      "amount_micro bigint NOT NULL CHECK(amount_micro>=0))")
        self.addCleanup(self.drop_journal,LEDGER_ALIAS,rb.ROLLBACK)
        with closing(t.connect(self.cfg[LEDGER_ALIAS],t.SOURCE_DB)) as src,src:
            source_id=t.identity(src,t.SOURCE_DB)
        with closing(t.connect(self.cfg["default"],t.DEST_DB)) as dst,dst:
            dest_id=t.identity(dst,t.DEST_DB)
            rb.lock_local(dst)  # deny unexpected local provider tables
        self.ids={"source":source_id,"destination":dest_id}
        self.assertNotEqual(source_id["oid"],dest_id["oid"])
        self.assertEqual(source_id["cluster"],dest_id["cluster"])
        # Explicit trusted fixture preparation; B1 SQL integration is separate.
        with closing(t.connect(self.cfg[LEDGER_ALIAS],t.SOURCE_DB)) as src,src:
            pk,self.payload=t.source_snapshot(src,self.request,self.ids)
            self.seal=t.digest(self.payload)
            t.prepare_intent(src,self.request,self.payload,self.seal,
                (pk,"allocation:production:"+self.request["destination"],self.request["allowance"]))
        self.srcgate=PhaseBoundary(self,"source")
        self.dstgate=PhaseBoundary(self,"destination")
        self.assert_shape("prepared",False)

    def body(self):
        return {"payload_text":t.canonical(self.payload),"source_digest":self.seal}

    def remote(self):
        # Trusted fixture readback after committed destination transaction.
        with closing(t.connect(self.cfg["default"],t.DEST_DB)) as dst,dst:
            rb.lock_local(dst)
            pk,policy=t.account(dst,self.request["destination"],lock=True)
            receipts=t.query(dst,f"SELECT transfer_id::text,digest,destination_ledger::text FROM {t.RECEIPT}")
            self.assertEqual(len(receipts),1)
            self.assertEqual(t.scalar(dst,f"SELECT count(*) FROM {t.A}"),1)
            rows=t.history(dst,pk)
            self.assertEqual(t.scalar(dst,f"SELECT count(*) FROM {t.R}"),len(rows))
            self.assertTrue(all(t.scalar(dst,f"SELECT count(*) FROM {name}")==0 for name in (t.X,t.I)))
            return {"receipt":list(receipts[0]),"policy":policy,"rows":rows}

    def copy_ack(self):
        self.dstgate.execute("copy",self.body())
        self.assert_shape("prepared",True)
        self.srcgate.execute("ack",dict(self.body(),remote=self.remote()))
        self.assert_shape("completed",True)

    def posting(self,amount):
        # Trusted fixture models already finalized text usage; not a new
        # paid request or a qualified operational settlement authority.
        account=BudgetAccount.objects.using("default").get()
        BudgetReservation.objects.using("default").create(
            id=uuid.uuid4(),account=account,environment="production",service_id="fixture",
            git_sha="a"*40,actor_id=7,reserved_micro=amount,observed_micro=amount,
            status=BudgetReservation.FINALIZED,outcome="fixture")
        BudgetAccount.objects.using("default").filter(pk=account.pk).update(
            finalized_micro=F("finalized_micro")+amount)

    def rollback_body(self):
        request={k:v for k,v in self.request.items() if k!="allowance"}
        with closing(t.connect(self.cfg[LEDGER_ALIAS],t.SOURCE_DB)) as src:
            with closing(t.connect(self.cfg["default"],t.DEST_DB)) as dst,dst,src:
                rb.lock_source(src)
                rb.lock_local(dst)
                plan,seal,booked=rb.inspect_rollback(src,dst,request,self.ids)
        self.assertFalse(booked)
        return dict(self.body(),remote=self.remote(),plan_text=t.canonical(plan)),seal

    def rejected(self,gate,op,body,reason):
        before=gate.read("snapshot")
        with closing(gate.open("writer")) as writer:
            grant=gate.grant(writer,op,body)
            with self.assertRaises(psycopg2.Error) as err:
                gate.apply(writer,grant)
            self.assertEqual(err.exception.pgcode,"42501")
            self.assertIn(reason,str(err.exception))
            writer.rollback()
        self.assertEqual(gate.read("snapshot"),before)
        self.assertTrue(any(row["receipt"] is None for row in gate.read("inspect")))

    def verify_rollback(self,expected,seal):
        request={k:v for k,v in self.request.items() if k!="allowance"}
        with closing(t.connect(self.cfg[LEDGER_ALIAS],t.SOURCE_DB)) as src:
            with closing(t.connect(self.cfg["default"],t.DEST_DB)) as dst,dst,src:
                rb.lock_source(src)
                rb.lock_local(dst)
                plan,actual,booked=rb.inspect_rollback(src,dst,request,self.ids)
                self.assertEqual((plan["amount_micro"],actual,booked),(expected,seal,True))
        self.src.refresh_from_db(using=LEDGER_ALIAS)
        self.assertEqual(self.src.consumed_before_micro,expected)
        self.assertTrue(self.src.emergency_stop)
        self.assertTrue(BudgetAccount.objects.using("default").get().emergency_stop)

    def test_native_copy_ack_rollback_exact_delta(self):
        self.copy_ack()
        self.posting(123)
        self.posting(77)
        body,seal=self.rollback_body()
        self.srcgate.execute("rollback",body)
        self.verify_rollback(200,seal)

    def test_native_zero_delta_rollback_receipt(self):
        self.copy_ack()
        body,seal=self.rollback_body()
        self.srcgate.execute("rollback",body)
        self.verify_rollback(0,seal)

    def test_copy_wrong_database_binding_denied(self):
        p=dict(self.payload,databases={"source":self.ids["destination"],
                                      "destination":self.ids["source"]})
        self.rejected(self.dstgate,"copy",{"payload_text":t.canonical(p),
                                          "source_digest":t.digest(p)},"TRANSFER_PAYLOAD")
        self.assert_shape("prepared",False)

    def test_copy_cap_exceeded_denied(self):
        p=dict(self.payload,request=dict(self.request,allowance=self.src.total_allowance_micro+1))
        self.rejected(self.dstgate,"copy",{"payload_text":t.canonical(p),
                                          "source_digest":t.digest(p)},"TRANSFER_PAYLOAD")
        self.assert_shape("prepared",False)

    def test_ack_missing_remote_receipt_denied(self):
        self.dstgate.execute("copy",self.body())
        remote=dict(self.remote(),receipt=None)
        self.rejected(self.srcgate,"ack",dict(self.body(),remote=remote),"REMOTE_EVIDENCE_BINDING")
        self.assert_shape("prepared",True)

    def test_ack_changed_history_denied(self):
        self.dstgate.execute("copy",self.body())
        remote=self.remote()
        remote["rows"][0][4]=999
        self.rejected(self.srcgate,"ack",dict(self.body(),remote=remote),"ACK_EVIDENCE")
        self.assert_shape("prepared",True)

    def test_rollback_forged_amount_denied(self):
        self.copy_ack()
        self.posting(123)
        body,_=self.rollback_body()
        import json
        plan=json.loads(body["plan_text"])
        plan["amount_micro"]=124
        self.rejected(self.srcgate,"rollback",dict(body,plan_text=t.canonical(plan)),"ROLLBACK_PLAN")
        self.src.refresh_from_db(using=LEDGER_ALIAS)
        self.assertEqual(self.src.consumed_before_micro,0)

    def test_rollback_over_cap_denied(self):
        self.copy_ack()
        self.posting(5000)
        self.rejected(self.srcgate,"rollback",dict(self.body(),remote=self.remote(),
                      plan_text="{}"),"ROLLBACK_CAP")
        self.src.refresh_from_db(using=LEDGER_ALIAS)
        self.assertEqual(self.src.consumed_before_micro,0)

    def test_destination_rollback_fences_old_grant_and_new_issue(self):
        gate=self.dstgate
        with closing(gate.open("writer")) as writer:
            grant=gate.grant(writer,"copy",self.body())
            gate.apply(writer,grant)
            writer.rollback()
            self.assert_shape("prepared",False)
            self.assertIsNone(gate.read("inspect")[0]["receipt"])
            with self.assertRaises(psycopg2.Error) as err:
                gate.apply(writer,grant)
            self.assertEqual(err.exception.pgcode,"42501")
            writer.rollback()
            with self.assertRaises(psycopg2.Error) as err:
                gate.grant(writer,"copy",self.body())
            self.assertEqual(err.exception.pgcode,"42501")
            writer.rollback()

    def test_direct_dml_and_unguarded_function_denied_both_databases(self):
        for gate in (self.srcgate,self.dstgate):
            for role in ("writer","issuer","observer"):
                with closing(gate.open(role)) as conn:
                    for table in gate.tables+[gate.s+".admission",gate.s+".pin"]:
                        key = ("transfer_id" if table in (t.INTENT,t.RECEIPT,rb.ROLLBACK)
                               else "grant_id" if table.endswith(".admission")
                               else "ids" if table.endswith(".pin") else "id")
                        for sql in (f"INSERT INTO {table} DEFAULT VALUES",
                                    f"UPDATE {table} SET {key}={key} WHERE false",
                                    f"DELETE FROM {table} WHERE false",
                                    f"TRUNCATE {table}"):
                            with self.assertRaises(psycopg2.Error) as err:
                                t.query(conn,sql)
                            self.assertEqual(err.exception.pgcode,"42501")
                            conn.rollback()
                    with self.assertRaises(psycopg2.Error) as err:
                        t.query(conn,f"SELECT {gate.s}.mutate('copy','{{}}'::jsonb)")
                    self.assertEqual(err.exception.pgcode,"42501")
                    conn.rollback()
                    with self.assertRaises(psycopg2.Error) as err:
                        t.query(conn,f"SET ROLE {gate.roles['owner']}")
                    self.assertEqual(err.exception.pgcode,"42501")
                    conn.rollback()
                    for seq in gate.seqs:
                        with self.assertRaises(psycopg2.Error) as err:
                            t.query(conn,"SELECT nextval(%s::regclass)",[seq])
                        self.assertEqual(err.exception.pgcode,"42501")
                        conn.rollback()
        self.assert_shape("prepared",False)


    def test_rollback_transaction_abort_preserves_allocation_and_fences_grant(self):
        self.copy_ack()
        self.posting(123)
        body,_=self.rollback_body()
        gate=self.srcgate
        before=gate.read("snapshot")
        with closing(gate.open("writer")) as writer:
            grant=gate.grant(writer,"rollback",body)
            gate.apply(writer,grant)
            writer.rollback()
            self.assertEqual(gate.read("snapshot"),before)
            self.assertEqual([row["operation"] for row in gate.read("inspect")
                              if row["receipt"] is None],["rollback"])
            with self.assertRaises(psycopg2.Error) as err:
                gate.apply(writer,grant)
            self.assertEqual(err.exception.pgcode,"42501")
            writer.rollback()
            with self.assertRaises(psycopg2.Error) as err:
                gate.grant(writer,"rollback",body)
            self.assertEqual(err.exception.pgcode,"42501")
            writer.rollback()

    def test_cross_database_writer_cannot_execute_foreign_boundary(self):
        for origin, target in ((self.srcgate,self.dstgate),(self.dstgate,self.srcgate)):
            with closing(psycopg2.connect(host="postgres",port=5432,dbname=target.db,
                    user=origin.roles["writer"],password=origin.passwords["writer"],
                    connect_timeout=5)) as conn:
                with self.assertRaises(psycopg2.Error) as err:
                    t.query(conn,f"SELECT {target.s}.apply(%s,%s,%s,'copy','{{}}'::jsonb)",
                            [str(uuid.uuid4()) for _ in range(3)])
                self.assertEqual(err.exception.pgcode,"42501")
                conn.rollback()
                with self.assertRaises(psycopg2.Error) as err:
                    t.query(conn,f"INSERT INTO {t.X} DEFAULT VALUES")
                self.assertEqual(err.exception.pgcode,"42501")
                conn.rollback()
        self.assert_shape("prepared",False)

    def test_copy_before_state_drift_denied_after_issuance(self):
        gate=self.dstgate
        with closing(gate.open("writer")) as writer:
            grant=gate.grant(writer,"copy",self.body())
            BudgetAccount.objects.using("default").create(
                ledger_id=uuid.uuid4(),total_allowance_micro=1,model_id="fixture",
                input_price_micro_per_mtok=1,output_price_micro_per_mtok=1,
                emergency_stop=True,allowed_environments="")
            before=gate.read("snapshot")
            with self.assertRaises(psycopg2.Error) as err:
                gate.apply(writer,grant)
            self.assertEqual(err.exception.pgcode,"42501")
            self.assertIn("ADMISSION_DENIED",str(err.exception))
            writer.rollback()
        self.assertEqual(gate.read("snapshot"),before)
        self.assertIsNone(gate.read("inspect")[0]["receipt"])


    def test_signed_copy_bridge_native_commit_and_replay_denial(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from apps.ai_ledger.tests import recovery28f_signed_admission_lab as signed

        gate = self.dstgate
        authority = Ed25519PrivateKey.generate()
        pinned = authority.public_key()
        body = self.body()
        with closing(gate.open("writer")) as writer:
            envelope = signed.prepare_envelope(gate, writer, body, pinned)
            signature = authority.sign(signed.signing_bytes(envelope))
            grant = signed.admit_copy(gate, writer, body, envelope, signature, pinned)
            receipt = gate.apply(writer, grant)
            writer.commit()
            self.assertEqual(receipt["after"], gate.read("snapshot"))
            self.assertEqual(gate.read("inspect")[0]["receipt"], receipt)
            with self.assertRaises(psycopg2.Error) as err:
                gate.apply(writer, grant)
            self.assertEqual(err.exception.pgcode, "42501")
            writer.rollback()
        self.assert_shape("prepared", True)

    def test_signed_copy_bridge_denies_wrong_key_tamper_expiry_and_body(self):
        import time
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from apps.ai_ledger.tests import recovery28f_signed_admission_lab as signed

        gate = self.dstgate
        authority = Ed25519PrivateKey.generate()
        foreign = Ed25519PrivateKey.generate()
        pinned = authority.public_key()
        body = self.body()
        before = gate.read("snapshot")
        with closing(gate.open("writer")) as writer:
            envelope = signed.prepare_envelope(gate, writer, body, pinned)
            signature = authority.sign(signed.signing_bytes(envelope))
            expired = signed.prepare_envelope(gate, writer, body, pinned,
                                              issued_at=int(time.time()) - 120)
            cases = (
                ("foreign-key", body, envelope,
                 foreign.sign(signed.signing_bytes(envelope)), "SIGNATURE_DENIED"),
                ("tamper", body, dict(envelope, operation="rollback"), signature, "SIGNATURE_DENIED"),
                ("wrong-body", dict(body, source_digest="0" * 64), envelope, signature,
                 "BINDING_DENIED:body_sha256"),
                ("expired", body, expired, authority.sign(signed.signing_bytes(expired)), "EXPIRY_DENIED"),
            )
            for name, request, proposal, sig, reason in cases:
                with self.subTest(case=name), self.assertRaisesRegex(ValueError, reason):
                    signed.admit_copy(gate, writer, request, proposal, sig, pinned)
                self.assertEqual(gate.read("inspect"), [])
                self.assertEqual(gate.read("snapshot"), before)
            writer.rollback()
        self.assert_shape("prepared", False)


    def test_signed_observation_requires_commit_then_verifies_exact_state(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from apps.ai_ledger.tests import recovery28f_signed_admission_lab as signed
        from apps.ai_ledger.tests import recovery28f_signed_observation_lab as observation

        gate = self.dstgate
        authority = Ed25519PrivateKey.generate()
        witness = Ed25519PrivateKey.generate()
        challenge = str(uuid.uuid4())
        body = self.body()
        with closing(gate.open("writer")) as writer:
            proposal = signed.prepare_envelope(gate, writer, body, authority.public_key())
            grant = signed.admit_copy(gate, writer, body, proposal,
                                      authority.sign(signed.signing_bytes(proposal)),
                                      authority.public_key())
            receipt = gate.apply(writer, grant)
            with self.assertRaisesRegex(ValueError, "WAIT_EVIDENCE"):
                observation.observe(gate, grant, challenge, witness)
            writer.commit()
        envelope, signature = observation.observe(gate, grant, challenge, witness)
        self.assertEqual(observation.verify(gate, grant, challenge, envelope,
                                            signature, witness.public_key()), receipt)
        # Existing ACK still trusts the fixture's semantic remote evidence.
        # This test does not claim that SQL enforces the observer signature.
        self.srcgate.execute("ack", dict(body, remote=self.remote()))
        self.assert_shape("completed", True)

    def test_signed_observation_rejects_wrong_key_challenge_expiry_and_drift(self):
        import time
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from apps.ai_ledger.tests import recovery28f_signed_observation_lab as observation

        gate = self.dstgate
        witness = Ed25519PrivateKey.generate()
        foreign = Ed25519PrivateKey.generate()
        challenge = str(uuid.uuid4())
        with closing(gate.open("writer")) as writer:
            grant = gate.grant(writer, "copy", self.body())
            gate.apply(writer, grant)
            writer.commit()
        envelope, signature = observation.observe(gate, grant, challenge, witness)
        expired = dict(envelope, observed_at=int(time.time()) - 90,
                       expires_at=int(time.time()) - 60)
        cases = (
            (challenge, envelope, foreign.sign(observation.signing_bytes(envelope)), "OBSERVATION_SIGNATURE"),
            (str(uuid.uuid4()), envelope, signature, "OBSERVATION_BINDING:challenge"),
            (challenge, dict(envelope, snapshot_sha256="0" * 64), signature, "OBSERVATION_SIGNATURE"),
            (challenge, expired, witness.sign(observation.signing_bytes(expired)), "OBSERVATION_EXPIRY"),
        )
        for expected_challenge, proposal, sig, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                observation.verify(gate, grant, expected_challenge, proposal, sig, witness.public_key())
        self.posting(1)
        with self.assertRaisesRegex(ValueError, "OBSERVATION_DRIFT"):
            observation.verify(gate, grant, challenge, envelope, signature, witness.public_key())
        self.assertEqual(self.srcgate.read("inspect"), [])
