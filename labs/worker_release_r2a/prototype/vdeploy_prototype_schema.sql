-- VORNEQ R2-A-R1 prototype: native deployment authority (LAB ONLY, synthetic)
-- Tested on PostgreSQL 16 as a design probe; NOT a PostgreSQL 18.7 qualification.
\set ON_ERROR_STOP on

-- ---------- roles (cluster-wide in this disposable LAB cluster only) ----------
CREATE ROLE vdeploy_owner NOLOGIN;                       -- owns schema, tables, functions
CREATE ROLE vdeploy_admit LOGIN;                          -- admission executor: EXECUTE only
CREATE ROLE vdeploy_ingest LOGIN;                         -- GitHub/runtime evidence ingestion: EXECUTE only
CREATE ROLE vdeploy_reconcile LOGIN;                      -- owner-operated reconciliation: EXECUTE only
CREATE ROLE vdeploy_reader LOGIN;                         -- read-only views
GRANT pg_read_all_stats TO vdeploy_owner;                 -- to see other backends' application_name

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON DATABASE lab FROM PUBLIC;
GRANT CONNECT ON DATABASE lab TO vdeploy_admit, vdeploy_ingest, vdeploy_reconcile, vdeploy_reader;
CREATE SCHEMA vdeploy AUTHORIZATION vdeploy_owner;
REVOKE ALL ON SCHEMA vdeploy FROM PUBLIC;
GRANT USAGE ON SCHEMA vdeploy TO vdeploy_admit, vdeploy_ingest, vdeploy_reconcile, vdeploy_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE vdeploy_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER ROLE vdeploy_admit SET statement_timeout = '10s';
ALTER ROLE vdeploy_admit SET lock_timeout = '5s';
ALTER ROLE vdeploy_admit SET idle_in_transaction_session_timeout = '15s';

SET ROLE vdeploy_owner;

-- ---------- reference data ----------
CREATE TABLE vdeploy.stage (
  singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  stage text NOT NULL CHECK (stage IN ('R2-A','R2-B','R2-C','R2-D','R2-E'))
);
INSERT INTO vdeploy.stage VALUES (true, 'R2-A');

CREATE TABLE vdeploy.authority_epoch (
  epoch_id uuid PRIMARY KEY,
  started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  db_system_identifier bigint NOT NULL,
  reason text NOT NULL CHECK (length(reason) BETWEEN 3 AND 500),
  is_current boolean NOT NULL DEFAULT true
);
CREATE UNIQUE INDEX one_current_epoch ON vdeploy.authority_epoch ((true)) WHERE is_current;

CREATE TABLE vdeploy.service (
  service_key text NOT NULL CHECK (service_key ~ '^[a-z][a-z0-9-]{2,62}$'),
  environment text NOT NULL CHECK (environment IN ('lab','staging','production')),
  provider_service_id text NOT NULL UNIQUE,
  PRIMARY KEY (service_key, environment),
  -- R2-A: only synthetic LAB services may exist
  CONSTRAINT r2a_lab_only CHECK (environment = 'lab' AND provider_service_id LIKE 'synthetic-%')
);

CREATE TABLE vdeploy.generation_counter (
  singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  epoch_id uuid NOT NULL REFERENCES vdeploy.authority_epoch,
  last_generation bigint NOT NULL CHECK (last_generation >= 0 AND last_generation < 9000000000000000000)
);

-- ---------- evidence & authorization (ingested, append-only) ----------
CREATE TABLE vdeploy.evidence (
  evidence_digest text PRIMARY KEY CHECK (evidence_digest ~ '^[0-9a-f]{64}$'),
  service_key text NOT NULL, environment text NOT NULL,
  sha text NOT NULL CHECK (sha ~ '^[0-9a-f]{40}$'),
  observed_at timestamptz NOT NULL,
  source text NOT NULL CHECK (source IN ('synthetic-lab')),       -- R2-B adds trusted collectors
  canonical_json text NOT NULL,
  ingested_by name NOT NULL,
  ingested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  FOREIGN KEY (service_key, environment) REFERENCES vdeploy.service,
  UNIQUE (evidence_digest, service_key, environment, sha)
);

CREATE TABLE vdeploy.authorization (
  auth_id text PRIMARY KEY CHECK (auth_id ~ '^[A-Z0-9][A-Z0-9-]{2,63}$'),
  owner_comment_id bigint NOT NULL UNIQUE CHECK (owner_comment_id > 0),
  owner_actor text NOT NULL,
  service_key text NOT NULL, environment text NOT NULL,
  sha text NOT NULL CHECK (sha ~ '^[0-9a-f]{40}$'),
  evidence_digest text NOT NULL,
  issued_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  epoch_id uuid NOT NULL REFERENCES vdeploy.authority_epoch,
  ingested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK (expires_at > issued_at AND expires_at <= issued_at + interval '30 minutes'),
  FOREIGN KEY (evidence_digest, service_key, environment, sha)
    REFERENCES vdeploy.evidence (evidence_digest, service_key, environment, sha),
  UNIQUE (auth_id, service_key, environment, sha, evidence_digest)
);

CREATE TABLE vdeploy.revocation (
  revocation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  auth_id text NOT NULL REFERENCES vdeploy.authorization,
  owner_comment_id bigint NOT NULL UNIQUE,
  issued_at timestamptz NOT NULL,
  ingested_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ---------- operations, barrier, state machine ----------
CREATE TABLE vdeploy.transition_rule (
  from_state text NOT NULL, to_state text NOT NULL,
  actor_role name NOT NULL, min_stage text NOT NULL,
  needs_evidence boolean NOT NULL,
  PRIMARY KEY (from_state, to_state, actor_role)
);
INSERT INTO vdeploy.transition_rule VALUES
 ('ADMITTED','SEND_INTENT','vdeploy_admit','R2-A',false),
 ('ADMITTED','RELEASED_NOT_SENT','vdeploy_admit','R2-A',false),
 ('ADMITTED','RELEASED_NOT_SENT','vdeploy_reconcile','R2-A',false),
 ('SEND_INTENT','PROVIDER_ACCEPTED','vdeploy_admit','R2-A',false),
 ('SEND_INTENT','PROVIDER_REJECTED','vdeploy_admit','R2-A',false),
 ('SEND_INTENT','RECONCILIATION_REQUIRED','vdeploy_admit','R2-A',false),
 ('SEND_INTENT','RECONCILIATION_REQUIRED','vdeploy_reconcile','R2-A',false),
 ('PROVIDER_ACCEPTED','RECONCILIATION_REQUIRED','vdeploy_reconcile','R2-A',false),
 ('PROVIDER_REJECTED','RECONCILED_FAILED','vdeploy_reconcile','R2-A',true),
 ('RECONCILIATION_REQUIRED','RECONCILED_FAILED','vdeploy_reconcile','R2-A',true),
 ('PROVIDER_ACCEPTED','OBSERVED_LIVE','vdeploy_reconcile','R2-C',true),
 ('RECONCILIATION_REQUIRED','OBSERVED_LIVE','vdeploy_reconcile','R2-C',true),
 ('OBSERVED_LIVE','RUNTIME_VERIFIED','vdeploy_reconcile','R2-D',true),
 ('RUNTIME_VERIFIED','QUALIFIED','vdeploy_reconcile','R2-E',true);

CREATE TABLE vdeploy.operation (
  op_id uuid PRIMARY KEY,
  epoch_id uuid NOT NULL REFERENCES vdeploy.authority_epoch,
  generation bigint NOT NULL UNIQUE,
  auth_id text NOT NULL UNIQUE,                      -- one consumption per authorization
  service_key text NOT NULL, environment text NOT NULL,
  sha text NOT NULL, evidence_digest text NOT NULL,
  state text NOT NULL CHECK (state IN ('ADMITTED','SEND_INTENT','PROVIDER_ACCEPTED','PROVIDER_REJECTED',
        'RECONCILIATION_REQUIRED','OBSERVED_LIVE','RUNTIME_VERIFIED',
        'RELEASED_NOT_SENT','RECONCILED_FAILED','QUALIFIED')),
  stop_requested boolean NOT NULL DEFAULT false,
  provider_deploy_id text,
  admitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  FOREIGN KEY (auth_id, service_key, environment, sha, evidence_digest)
    REFERENCES vdeploy.authorization (auth_id, service_key, environment, sha, evidence_digest),
  CHECK (provider_deploy_id IS NULL OR provider_deploy_id LIKE 'synthetic-%')   -- R2-A
);
-- THE BARRIER: at most one unresolved operation per service/environment, enforced by PostgreSQL.
CREATE UNIQUE INDEX one_unresolved_operation ON vdeploy.operation (service_key, environment)
  WHERE state NOT IN ('RELEASED_NOT_SENT','RECONCILED_FAILED','QUALIFIED');

CREATE TABLE vdeploy.operation_event (           -- append-only, hash-chained per operation
  event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  op_id uuid NOT NULL REFERENCES vdeploy.operation,
  seq integer NOT NULL,
  from_state text, to_state text NOT NULL, kind text NOT NULL,
  actor name NOT NULL, reason text NOT NULL,
  evidence_digest text CHECK (evidence_digest IS NULL OR evidence_digest ~ '^[0-9a-f]{64}$'),
  prev_hash text NOT NULL, event_hash text NOT NULL UNIQUE,
  recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  UNIQUE (op_id, seq)
);

-- ---------- append-only guards (defence in depth; runtime roles have no DML anyway) ----------
CREATE FUNCTION vdeploy.reject_mutation() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp AS $$
BEGIN RAISE EXCEPTION 'APPEND_ONLY_VIOLATION on %', TG_TABLE_NAME USING ERRCODE = 'P0001'; END $$;
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['evidence','authorization','revocation','operation_event','authority_epoch'] LOOP
    EXECUTE format('CREATE TRIGGER no_update_delete BEFORE UPDATE OR DELETE ON vdeploy.%I FOR EACH ROW EXECUTE FUNCTION vdeploy.reject_mutation()', t);
    EXECUTE format('CREATE TRIGGER no_truncate BEFORE TRUNCATE ON vdeploy.%I FOR EACH STATEMENT EXECUTE FUNCTION vdeploy.reject_mutation()', t);
  END LOOP; END $$;
-- authority_epoch.is_current must be switchable by owner procedure only -> drop its row trigger for UPDATE, keep DELETE/TRUNCATE
DROP TRIGGER no_update_delete ON vdeploy.authority_epoch;
CREATE TRIGGER no_delete BEFORE DELETE ON vdeploy.authority_epoch FOR EACH ROW EXECUTE FUNCTION vdeploy.reject_mutation();
-- operation rows: state may change only through vdeploy.transition(); identity columns are immutable
CREATE FUNCTION vdeploy.guard_operation() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'APPEND_ONLY_VIOLATION on operation'; END IF;
  IF (NEW.op_id, NEW.epoch_id, NEW.generation, NEW.auth_id, NEW.service_key, NEW.environment, NEW.sha, NEW.evidence_digest, NEW.admitted_at)
     IS DISTINCT FROM (OLD.op_id, OLD.epoch_id, OLD.generation, OLD.auth_id, OLD.service_key, OLD.environment, OLD.sha, OLD.evidence_digest, OLD.admitted_at)
  THEN RAISE EXCEPTION 'IMMUTABLE_OPERATION_IDENTITY'; END IF;
  IF OLD.stop_requested AND NOT NEW.stop_requested THEN RAISE EXCEPTION 'STOP_REQUEST_IRREVOCABLE'; END IF;
  IF current_setting('vdeploy.in_transition', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION 'OPERATION_UPDATE_OUTSIDE_TRANSITION'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard BEFORE UPDATE OR DELETE ON vdeploy.operation FOR EACH ROW EXECUTE FUNCTION vdeploy.guard_operation();
CREATE TRIGGER no_truncate BEFORE TRUNCATE ON vdeploy.operation FOR EACH STATEMENT EXECUTE FUNCTION vdeploy.reject_mutation();

-- ---------- internal helpers ----------
CREATE FUNCTION vdeploy._append_event(p_op uuid, p_from text, p_to text, p_kind text, p_reason text, p_evd text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_seq int; v_prev text; v_hash text;
BEGIN
  SELECT coalesce(max(e.seq),0), coalesce((SELECT e2.event_hash FROM vdeploy.operation_event e2 WHERE e2.op_id = p_op ORDER BY e2.seq DESC LIMIT 1), repeat('0',64))
    INTO v_seq, v_prev FROM vdeploy.operation_event e WHERE e.op_id = p_op;
  v_hash := encode(pg_catalog.sha256(convert_to(concat_ws('|','vorneq.deploy.event.v1', v_prev, p_op::text, (v_seq+1)::text,
            coalesce(p_from,''), p_to, p_kind, session_user, p_reason, coalesce(p_evd,'')), 'UTF8')), 'hex');
  INSERT INTO vdeploy.operation_event(op_id, seq, from_state, to_state, kind, actor, reason, evidence_digest, prev_hash, event_hash)
  VALUES (p_op, v_seq+1, p_from, p_to, p_kind, session_user, p_reason, p_evd, v_prev, v_hash);
END $$;
REVOKE ALL ON FUNCTION vdeploy._append_event(uuid,text,text,text,text,text) FROM PUBLIC;

CREATE FUNCTION vdeploy._caller_role() RETURNS name LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp AS $$
  SELECT CASE WHEN pg_has_role(session_user,'vdeploy_reconcile','MEMBER') THEN 'vdeploy_reconcile'::name
              WHEN pg_has_role(session_user,'vdeploy_admit','MEMBER') THEN 'vdeploy_admit'::name
              WHEN pg_has_role(session_user,'vdeploy_ingest','MEMBER') THEN 'vdeploy_ingest'::name END $$;
REVOKE ALL ON FUNCTION vdeploy._caller_role() FROM PUBLIC;

-- ---------- ingestion (vdeploy_ingest) ----------
CREATE FUNCTION vdeploy.ingest_evidence(p_service text, p_env text, p_sha text, p_observed_at timestamptz, p_canonical_json text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_digest text;
BEGIN
  IF vdeploy._caller_role() IS DISTINCT FROM 'vdeploy_ingest' THEN RAISE EXCEPTION 'CALLER_NOT_AUTHORIZED'; END IF;
  -- digest is derived by the database from the canonical bytes, never accepted from the caller
  v_digest := encode(pg_catalog.sha256(convert_to('vorneq.deploy.evidence.v1|' || p_canonical_json, 'UTF8')), 'hex');
  INSERT INTO vdeploy.evidence(evidence_digest, service_key, environment, sha, observed_at, source, canonical_json, ingested_by)
  VALUES (v_digest, p_service, p_env, p_sha, p_observed_at, 'synthetic-lab', p_canonical_json, session_user);
  RETURN v_digest;
END $$;

CREATE FUNCTION vdeploy.ingest_authorization(p_auth text, p_comment bigint, p_actor text, p_service text, p_env text,
                                             p_sha text, p_evd text, p_issued timestamptz, p_expires timestamptz)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_epoch uuid;
BEGIN
  IF vdeploy._caller_role() IS DISTINCT FROM 'vdeploy_ingest' THEN RAISE EXCEPTION 'CALLER_NOT_AUTHORIZED'; END IF;
  SELECT epoch_id INTO STRICT v_epoch FROM vdeploy.authority_epoch WHERE is_current;
  INSERT INTO vdeploy.authorization(auth_id, owner_comment_id, owner_actor, service_key, environment, sha, evidence_digest, issued_at, expires_at, epoch_id)
  VALUES (p_auth, p_comment, p_actor, p_service, p_env, p_sha, p_evd, p_issued, p_expires, v_epoch);
END $$;

-- lock order everywhere: service -> authorization -> operation
CREATE FUNCTION vdeploy.ingest_revocation(p_auth text, p_comment bigint, p_issued timestamptz)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE a vdeploy.authorization%ROWTYPE; o vdeploy.operation%ROWTYPE;
BEGIN
  IF vdeploy._caller_role() IS DISTINCT FROM 'vdeploy_ingest' THEN RAISE EXCEPTION 'CALLER_NOT_AUTHORIZED'; END IF;
  SELECT * INTO STRICT a FROM vdeploy.authorization WHERE auth_id = p_auth;
  PERFORM 1 FROM vdeploy.service WHERE service_key = a.service_key AND environment = a.environment FOR UPDATE;
  PERFORM 1 FROM vdeploy.authorization WHERE auth_id = p_auth FOR UPDATE;
  INSERT INTO vdeploy.revocation(auth_id, owner_comment_id, issued_at) VALUES (p_auth, p_comment, p_issued);
  SELECT * INTO o FROM vdeploy.operation WHERE auth_id = p_auth FOR UPDATE;
  IF NOT FOUND THEN RETURN 'REVOKED_BEFORE_ADMISSION'; END IF;
  PERFORM set_config('vdeploy.in_transition','on',true);
  IF o.state = 'ADMITTED' THEN
    UPDATE vdeploy.operation SET state = 'RELEASED_NOT_SENT', stop_requested = true WHERE op_id = o.op_id;
    PERFORM vdeploy._append_event(o.op_id, o.state, 'RELEASED_NOT_SENT', 'REVOKED_AFTER_CONSUMPTION', 'owner revocation before send intent', NULL);
    PERFORM set_config('vdeploy.in_transition','off',true);
    RETURN 'REVOKED_AFTER_CONSUMPTION_BEFORE_INTENT';
  ELSIF o.state IN ('RELEASED_NOT_SENT','RECONCILED_FAILED','QUALIFIED') THEN
    PERFORM set_config('vdeploy.in_transition','off',true);
    RETURN 'REVOKED_AFTER_TERMINAL';
  ELSE
    UPDATE vdeploy.operation SET stop_requested = true WHERE op_id = o.op_id;
    PERFORM vdeploy._append_event(o.op_id, o.state, o.state, 'STOP_REQUESTED_AFTER_INTENT', 'owner revocation after send intent; external outcome not cancelled by this record', NULL);
    PERFORM set_config('vdeploy.in_transition','off',true);
    RETURN 'STOP_REQUESTED_AFTER_INTENT';
  END IF;
END $$;

-- ---------- admission (vdeploy_admit) ----------
CREATE FUNCTION vdeploy.admit(p_op uuid, p_auth text)
RETURNS TABLE(op_id uuid, generation bigint, state text, idempotent boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE a vdeploy.authorization%ROWTYPE; ev vdeploy.evidence%ROWTYPE; ep vdeploy.authority_epoch%ROWTYPE;
        existing vdeploy.operation%ROWTYPE; v_gen bigint; v_now timestamptz := clock_timestamp();
BEGIN
  IF vdeploy._caller_role() IS DISTINCT FROM 'vdeploy_admit' THEN RAISE EXCEPTION 'CALLER_NOT_AUTHORIZED'; END IF;
  IF current_setting('application_name') IS DISTINCT FROM 'vdeploy:' || p_op::text THEN
    RAISE EXCEPTION 'APPLICATION_NAME_MUST_BIND_OPERATION'; END IF;
  SELECT * INTO a FROM vdeploy.authorization WHERE auth_id = p_auth;
  IF NOT FOUND THEN RAISE EXCEPTION 'AUTHORIZATION_UNKNOWN'; END IF;
  -- 1. service lock (serialises all admissions/revocations for this service)
  PERFORM 1 FROM vdeploy.service WHERE service_key = a.service_key AND environment = a.environment FOR UPDATE;
  -- 2. authorization lock
  PERFORM 1 FROM vdeploy.authorization WHERE auth_id = p_auth FOR UPDATE;
  -- idempotent replay with the same stable operation id
  SELECT * INTO existing FROM vdeploy.operation o WHERE o.op_id = p_op;
  IF FOUND THEN
    IF existing.auth_id <> p_auth THEN RAISE EXCEPTION 'OPERATION_ID_BOUND_TO_OTHER_AUTHORIZATION'; END IF;
    RETURN QUERY SELECT existing.op_id, existing.generation, existing.state, true; RETURN;
  END IF;
  IF EXISTS (SELECT 1 FROM vdeploy.operation o WHERE o.auth_id = p_auth) THEN RAISE EXCEPTION 'AUTHORIZATION_ALREADY_CONSUMED'; END IF;
  IF EXISTS (SELECT 1 FROM vdeploy.revocation r WHERE r.auth_id = p_auth) THEN RAISE EXCEPTION 'AUTHORIZATION_REVOKED'; END IF;
  SELECT * INTO STRICT ep FROM vdeploy.authority_epoch WHERE is_current;
  IF a.epoch_id <> ep.epoch_id OR a.issued_at < ep.started_at THEN RAISE EXCEPTION 'AUTHORIZATION_FROM_PREVIOUS_EPOCH'; END IF;
  IF v_now >= a.expires_at THEN RAISE EXCEPTION 'AUTHORIZATION_EXPIRED'; END IF;
  IF a.issued_at > v_now + interval '30 seconds' THEN RAISE EXCEPTION 'AUTHORIZATION_FROM_FUTURE'; END IF;
  SELECT * INTO STRICT ev FROM vdeploy.evidence WHERE evidence_digest = a.evidence_digest;
  IF ev.observed_at < v_now - interval '5 minutes' THEN RAISE EXCEPTION 'EVIDENCE_STALE'; END IF;
  IF ev.observed_at > v_now + interval '30 seconds' THEN RAISE EXCEPTION 'EVIDENCE_FROM_FUTURE'; END IF;
  IF EXISTS (SELECT 1 FROM vdeploy.operation o WHERE o.service_key = a.service_key AND o.environment = a.environment
             AND o.state NOT IN ('RELEASED_NOT_SENT','RECONCILED_FAILED','QUALIFIED')) THEN
    RAISE EXCEPTION 'BARRIER_HELD_BY_UNRESOLVED_OPERATION'; END IF;
  UPDATE vdeploy.generation_counter g SET last_generation = g.last_generation + 1
   WHERE g.epoch_id = ep.epoch_id RETURNING g.last_generation INTO STRICT v_gen;
  INSERT INTO vdeploy.operation(op_id, epoch_id, generation, auth_id, service_key, environment, sha, evidence_digest, state)
  VALUES (p_op, ep.epoch_id, v_gen, p_auth, a.service_key, a.environment, a.sha, a.evidence_digest, 'ADMITTED');
  PERFORM vdeploy._append_event(p_op, NULL, 'ADMITTED', 'CONSUMED_AND_BARRIER_ACQUIRED', 'admission', a.evidence_digest);
  RETURN QUERY SELECT p_op, v_gen, 'ADMITTED'::text, false;
END $$;

-- ---------- transitions (state machine enforced in the database) ----------
CREATE FUNCTION vdeploy.transition(p_op uuid, p_generation bigint, p_from text, p_to text, p_reason text,
                                   p_evidence_digest text DEFAULT NULL, p_provider_deploy_id text DEFAULT NULL)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE o vdeploy.operation%ROWTYPE; r vdeploy.transition_rule%ROWTYPE; v_role name := vdeploy._caller_role();
        v_stage text; a vdeploy.authorization%ROWTYPE;
BEGIN
  IF v_role IS NULL OR v_role = 'vdeploy_ingest' THEN RAISE EXCEPTION 'CALLER_NOT_AUTHORIZED'; END IF;
  SELECT * INTO o FROM vdeploy.operation WHERE op_id = p_op;
  IF NOT FOUND THEN RAISE EXCEPTION 'OPERATION_UNKNOWN'; END IF;
  PERFORM 1 FROM vdeploy.service WHERE service_key = o.service_key AND environment = o.environment FOR UPDATE;
  PERFORM 1 FROM vdeploy.authorization WHERE auth_id = o.auth_id FOR UPDATE;
  SELECT * INTO STRICT o FROM vdeploy.operation WHERE op_id = p_op FOR UPDATE;
  IF o.generation <> p_generation THEN RAISE EXCEPTION 'STALE_GENERATION'; END IF;
  IF o.state <> p_from THEN RAISE EXCEPTION 'STATE_MISMATCH current=% claimed=%', o.state, p_from; END IF;
  SELECT * INTO r FROM vdeploy.transition_rule WHERE from_state = p_from AND to_state = p_to AND actor_role = v_role;
  IF NOT FOUND THEN RAISE EXCEPTION 'TRANSITION_NOT_PERMITTED % -> % for %', p_from, p_to, v_role; END IF;
  SELECT stage INTO STRICT v_stage FROM vdeploy.stage;
  IF r.min_stage > v_stage THEN RAISE EXCEPTION 'TRANSITION_NOT_AVAILABLE_IN_STAGE % (needs %)', v_stage, r.min_stage; END IF;
  IF r.needs_evidence AND (p_evidence_digest IS NULL OR NOT EXISTS (SELECT 1 FROM vdeploy.evidence e WHERE e.evidence_digest = p_evidence_digest
        AND e.service_key = o.service_key AND e.environment = o.environment)) THEN
    RAISE EXCEPTION 'RECONCILIATION_EVIDENCE_REQUIRED'; END IF;
  IF p_to = 'SEND_INTENT' THEN   -- external-admission linearisation point
    IF o.stop_requested OR EXISTS (SELECT 1 FROM vdeploy.revocation v WHERE v.auth_id = o.auth_id) THEN RAISE EXCEPTION 'AUTHORIZATION_REVOKED'; END IF;
    SELECT * INTO STRICT a FROM vdeploy.authorization WHERE auth_id = o.auth_id;
    IF clock_timestamp() >= a.expires_at THEN RAISE EXCEPTION 'AUTHORIZATION_EXPIRED_BEFORE_INTENT'; END IF;
  END IF;
  IF p_to = 'PROVIDER_ACCEPTED' AND p_provider_deploy_id IS NULL THEN RAISE EXCEPTION 'PROVIDER_DEPLOY_ID_REQUIRED'; END IF;
  PERFORM set_config('vdeploy.in_transition','on',true);
  UPDATE vdeploy.operation SET state = p_to, provider_deploy_id = coalesce(p_provider_deploy_id, provider_deploy_id) WHERE op_id = p_op;
  PERFORM vdeploy._append_event(p_op, p_from, p_to, 'TRANSITION', p_reason, p_evidence_digest);
  PERFORM set_config('vdeploy.in_transition','off',true);
  RETURN p_to;
END $$;

-- ---------- unknown-COMMIT readback ----------
CREATE FUNCTION vdeploy.operation_outcome(p_op uuid, p_auth text)
RETURNS TABLE(outcome text, state text, generation bigint)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE a vdeploy.authorization%ROWTYPE; o vdeploy.operation%ROWTYPE;
BEGIN
  IF vdeploy._caller_role() IS NULL OR vdeploy._caller_role() = 'vdeploy_ingest' THEN RAISE EXCEPTION 'CALLER_NOT_AUTHORIZED'; END IF;
  -- an old backend that still carries this operation id may still commit: answer IN_PROGRESS
  IF EXISTS (SELECT 1 FROM pg_catalog.pg_stat_activity s WHERE s.application_name = 'vdeploy:' || p_op::text AND s.pid <> pg_backend_pid()) THEN
    RETURN QUERY SELECT 'IN_PROGRESS'::text, NULL::text, NULL::bigint; RETURN; END IF;
  SELECT * INTO a FROM vdeploy.authorization WHERE auth_id = p_auth;
  IF NOT FOUND THEN RAISE EXCEPTION 'AUTHORIZATION_UNKNOWN'; END IF;
  -- waits for any in-flight admission holding the service lock
  PERFORM 1 FROM vdeploy.service WHERE service_key = a.service_key AND environment = a.environment FOR SHARE;
  SELECT * INTO o FROM vdeploy.operation x WHERE x.op_id = p_op;
  IF FOUND THEN RETURN QUERY SELECT 'COMMITTED'::text, o.state, o.generation; RETURN; END IF;
  IF EXISTS (SELECT 1 FROM vdeploy.operation x WHERE x.auth_id = p_auth) THEN
    RETURN QUERY SELECT 'AUTHORIZATION_CONSUMED_BY_OTHER_OPERATION'::text, NULL::text, NULL::bigint; RETURN; END IF;
  RETURN QUERY SELECT 'NOT_COMMITTED'::text, NULL::text, NULL::bigint;
END $$;

-- ---------- grants: EXECUTE only, no table DML for any runtime role ----------
REVOKE ALL ON ALL TABLES IN SCHEMA vdeploy FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA vdeploy FROM PUBLIC;
GRANT EXECUTE ON FUNCTION vdeploy.ingest_evidence(text,text,text,timestamptz,text),
                          vdeploy.ingest_authorization(text,bigint,text,text,text,text,text,timestamptz,timestamptz),
                          vdeploy.ingest_revocation(text,bigint,timestamptz) TO vdeploy_ingest;
GRANT EXECUTE ON FUNCTION vdeploy.admit(uuid,text) TO vdeploy_admit;
GRANT EXECUTE ON FUNCTION vdeploy.transition(uuid,bigint,text,text,text,text,text),
                          vdeploy.operation_outcome(uuid,text) TO vdeploy_admit, vdeploy_reconcile;
CREATE VIEW vdeploy.operation_status WITH (security_barrier) AS
  SELECT op_id, generation, service_key, environment, sha, state, stop_requested, admitted_at FROM vdeploy.operation;
GRANT SELECT ON vdeploy.operation_status TO vdeploy_reader;
RESET ROLE;
