-- R3-B completion: irreversible LAB-only schema revision 2, BEFORE any evidence.
-- No deployment, admission, provider, or operational recovery function.
\set ON_ERROR_STOP on
BEGIN;
DO $guard$
BEGIN
 IF current_database() <> 'lab'
    OR current_setting('vdeploy.r3b_lab_mode',true) IS DISTINCT FROM 'R3B_DISPOSABLE_ONLY'
    OR current_setting('server_version_num') <> '180007'
    OR current_setting('server_encoding') <> 'UTF8'
    OR current_setting('fsync') <> 'on'
    OR current_setting('synchronous_commit') <> 'on'
    OR current_setting('full_page_writes') <> 'on'
    OR session_user <> 'postgres'
    OR to_regclass('vdeploy.r3b_schema_status') IS NULL
 THEN RAISE EXCEPTION 'R3B2_DISPOSABLE_DB_REQUIRED'; END IF;
END
$guard$;
-- Narrow system identity capability, ONLY in the disposable cluster.
GRANT EXECUTE ON FUNCTION pg_catalog.pg_control_system() TO vdeploy_owner;
REVOKE pg_read_all_stats FROM vdeploy_owner;
ALTER ROLE vdeploy_ingest SET statement_timeout = '10s';
ALTER ROLE vdeploy_ingest SET lock_timeout = '5s';
ALTER ROLE vdeploy_ingest SET idle_in_transaction_session_timeout = '15s';
ALTER ROLE vdeploy_reconcile SET statement_timeout = '10s';
ALTER ROLE vdeploy_reconcile SET lock_timeout = '5s';
ALTER ROLE vdeploy_reconcile SET idle_in_transaction_session_timeout = '15s';
ALTER ROLE vdeploy_reader SET statement_timeout = '10s';
ALTER ROLE vdeploy_reader SET lock_timeout = '5s';
ALTER ROLE vdeploy_reader SET idle_in_transaction_session_timeout = '15s';
SET LOCAL ROLE vdeploy_owner;
LOCK TABLE vdeploy.stage, vdeploy.authority_epoch, vdeploy.generation_counter,
 vdeploy.service, vdeploy.evidence, vdeploy.authorization, vdeploy.revocation,
 vdeploy.operation, vdeploy.operation_event IN ACCESS EXCLUSIVE MODE;
DO $guard$
BEGIN
 IF (SELECT revision FROM vdeploy.r3b_schema_status) IS DISTINCT FROM 'R3B_SCHEMA_REVISION_1'
    OR (SELECT stage FROM vdeploy.stage) IS DISTINCT FROM 'R2-A'
    OR EXISTS (SELECT FROM vdeploy.authority_epoch)
    OR EXISTS (SELECT FROM vdeploy.generation_counter)
    OR EXISTS (SELECT FROM vdeploy.service)
    OR EXISTS (SELECT FROM vdeploy.evidence)
    OR EXISTS (SELECT FROM vdeploy.authorization)
    OR EXISTS (SELECT FROM vdeploy.revocation)
    OR EXISTS (SELECT FROM vdeploy.operation)
    OR EXISTS (SELECT FROM vdeploy.operation_event)
 THEN RAISE EXCEPTION 'R3B2_REFUSE_NONEMPTY_OR_WRONG_STAGE'; END IF;
END
$guard$;

-- Explicit stage, not lexicographic comparison (old transition code disabled).
ALTER TABLE vdeploy.stage DROP CONSTRAINT stage_stage_check;
UPDATE vdeploy.stage SET stage='R3-B';
ALTER TABLE vdeploy.stage ADD CONSTRAINT r3b_stage_only CHECK (stage='R3-B');
CREATE TRIGGER r3b_stage_immutable BEFORE UPDATE OR DELETE ON vdeploy.stage
 FOR EACH ROW EXECUTE FUNCTION vdeploy.reject_mutation();
CREATE TRIGGER r3b_stage_no_truncate BEFORE TRUNCATE ON vdeploy.stage
 FOR EACH STATEMENT EXECUTE FUNCTION vdeploy.reject_mutation();
CREATE TRIGGER r3b_epoch_immutable BEFORE UPDATE ON vdeploy.authority_epoch
 FOR EACH ROW EXECUTE FUNCTION vdeploy.reject_mutation();
CREATE TRIGGER r3b_service_immutable BEFORE UPDATE OR DELETE ON vdeploy.service
 FOR EACH ROW EXECUTE FUNCTION vdeploy.reject_mutation();
CREATE TRIGGER r3b_service_no_truncate BEFORE TRUNCATE ON vdeploy.service
 FOR EACH STATEMENT EXECUTE FUNCTION vdeploy.reject_mutation();

-- Distinguish the canonical governance digest (plain SHA-256 of exact bytes)
-- from the existing native domain-separated digest. Constraints prove only
-- byte binding; authenticated provenance and canonical parsing remain R3-C.
ALTER TABLE vdeploy.evidence ADD COLUMN governance_digest text NOT NULL;
ALTER TABLE vdeploy.evidence ADD CONSTRAINT evidence_governance_digest_binding
 CHECK (governance_digest = encode(sha256(convert_to(canonical_json,'UTF8')),'hex'));
ALTER TABLE vdeploy.evidence ADD CONSTRAINT evidence_native_digest_binding
 CHECK (evidence_digest = encode(sha256(convert_to('vorneq.deploy.evidence.v1|'||canonical_json,'UTF8')),'hex'));
ALTER TABLE vdeploy.evidence ADD CONSTRAINT evidence_object_only
 CHECK (jsonb_typeof(canonical_json::jsonb)='object');
ALTER TABLE vdeploy.authorization ADD CONSTRAINT r3b_owner_actor_exact
 CHECK (owner_actor='13640226');

-- Preserve old names for compatibility/negative tests, but remove their previous
-- behavior. An accidental regrant cannot expose prototype admission or inferred
-- NOT_COMMITTED. No automatic retry or state mutation in this schema revision.
CREATE OR REPLACE FUNCTION vdeploy.ingest_evidence(p_service text,p_env text,p_sha text,p_observed_at timestamptz,p_canonical_json text)
 RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 BEGIN RAISE EXCEPTION 'R3B_LEGACY_DISABLED'; END $$;
CREATE OR REPLACE FUNCTION vdeploy.ingest_authorization(p_auth text,p_comment bigint,p_actor text,p_service text,p_env text,p_sha text,p_evd text,p_issued timestamptz,p_expires timestamptz)
 RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 BEGIN RAISE EXCEPTION 'R3B_LEGACY_DISABLED'; END $$;
CREATE OR REPLACE FUNCTION vdeploy.ingest_revocation(p_auth text,p_comment bigint,p_issued timestamptz)
 RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 BEGIN RAISE EXCEPTION 'R3B_LEGACY_DISABLED'; END $$;
CREATE OR REPLACE FUNCTION vdeploy.admit(p_op uuid,p_auth text)
 RETURNS TABLE(op_id uuid,generation bigint,state text,idempotent boolean)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 BEGIN RAISE EXCEPTION 'R3B_LEGACY_DISABLED'; END $$;
CREATE OR REPLACE FUNCTION vdeploy.transition(p_op uuid,p_generation bigint,p_from text,p_to text,p_reason text,
 p_evidence_digest text DEFAULT NULL,p_provider_deploy_id text DEFAULT NULL)
 RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 BEGIN RAISE EXCEPTION 'R3B_LEGACY_DISABLED'; END $$;
CREATE OR REPLACE FUNCTION vdeploy.operation_outcome(p_op uuid,p_auth text)
 RETURNS TABLE(outcome text,state text,generation bigint)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 BEGIN RAISE EXCEPTION 'R3B_LEGACY_DISABLED'; END $$;

CREATE OR REPLACE FUNCTION vdeploy._seal_event_v2()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE o vdeploy.operation%ROWTYPE;
        a vdeploy.authorization%ROWTYPE;
        ev vdeploy.evidence%ROWTYPE;
        svc vdeploy.service%ROWTYPE;
        ep vdeploy.authority_epoch%ROWTYPE;
        previous vdeploy.operation_event%ROWTYPE;
BEGIN
  SELECT * INTO STRICT o FROM vdeploy.operation WHERE op_id = NEW.op_id FOR UPDATE;
  SELECT * INTO STRICT a FROM vdeploy.authorization WHERE auth_id = o.auth_id;
  SELECT * INTO STRICT ev FROM vdeploy.evidence WHERE evidence_digest = o.evidence_digest;
  SELECT * INTO STRICT svc FROM vdeploy.service WHERE service_key = o.service_key AND environment = o.environment;
  SELECT * INTO STRICT ep FROM vdeploy.authority_epoch WHERE epoch_id = o.epoch_id;
  SELECT * INTO previous FROM vdeploy.operation_event
    WHERE op_id = NEW.op_id ORDER BY seq DESC LIMIT 1;
  IF FOUND THEN
    NEW.seq := previous.seq + 1;
    NEW.prev_hash := previous.event_hash;
  ELSE
    NEW.seq := 1;
    NEW.prev_hash := repeat('0',64);
  END IF;
  NEW.recorded_at := clock_timestamp();
  NEW.actor := session_user;
  NEW.hash_version := 2;
  NEW.operation_binding := jsonb_build_object(
      'epoch_id', o.epoch_id::text, 'generation', o.generation, 'auth_id', o.auth_id,
      'service_key', o.service_key, 'environment', o.environment, 'sha', o.sha,
      'provider_service_id', svc.provider_service_id, 'db_system_identifier', ep.db_system_identifier,
      'evidence_digest', o.evidence_digest, 'governance_digest', ev.governance_digest, 'state', o.state,
      'stop_requested', o.stop_requested, 'provider_deploy_id', o.provider_deploy_id,
      'admitted_at', to_char(o.admitted_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'owner_comment_id', a.owner_comment_id, 'owner_actor', a.owner_actor,
      'issued_at', to_char(a.issued_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'expires_at', to_char(a.expires_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'evidence_observed_at', to_char(ev.observed_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
  NEW.event_hash := encode(sha256(vdeploy._event_bytes_v2(NEW)), 'hex');
  RETURN NEW;
END $$;

-- Narrow, immutable-snapshot readback for a synthetic schema receipt.
-- A verified local chain is not a COMMITTED decision, authorization, external
-- checkpoint or a proof of absence. The function never mutates or authorizes.
CREATE FUNCTION vdeploy.inspect_lab_receipt(
 p_op uuid,p_auth text,p_epoch uuid,p_service text,p_env text,p_sha text,
 p_native_digest text,p_governance_digest text,p_generation bigint,p_system_id bigint)
 RETURNS TABLE(status text,event_count integer,head_hash text)
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE o vdeploy.operation%ROWTYPE;
 a vdeploy.authorization%ROWTYPE;
 ev vdeploy.evidence%ROWTYPE;
 ep vdeploy.authority_epoch%ROWTYPE;
 svc vdeploy.service%ROWTYPE;
 e vdeploy.operation_event%ROWTYPE;
 n integer:=0;
 prev text:=repeat('0',64);
 last_state text;
 last_stop text;
 last_provider text;
BEGIN
 IF session_user <> 'vdeploy_reader' THEN RAISE EXCEPTION 'R3B_READER_REQUIRED' USING ERRCODE='42501'; END IF;
 IF current_database()<>'lab'
    OR current_setting('server_version_num')<>'180007'
    OR current_setting('server_encoding')<>'UTF8'
    OR current_setting('fsync')<>'on'
    OR current_setting('synchronous_commit')<>'on'
    OR current_setting('full_page_writes')<>'on'
    OR (SELECT stage FROM vdeploy.stage) IS DISTINCT FROM 'R3-B'
    OR (SELECT system_identifier FROM pg_catalog.pg_control_system()) IS DISTINCT FROM p_system_id
 THEN RETURN QUERY SELECT 'HOLD_DATABASE_IDENTITY'::text,NULL::integer,NULL::text; RETURN; END IF;
 SELECT * INTO ep FROM vdeploy.authority_epoch WHERE is_current;
 IF NOT FOUND OR ep.epoch_id IS DISTINCT FROM p_epoch
    OR ep.db_system_identifier IS DISTINCT FROM p_system_id
 THEN RETURN QUERY SELECT 'HOLD_AUTHORITY_IDENTITY'::text,NULL::integer,NULL::text; RETURN; END IF;
 SELECT * INTO o FROM vdeploy.operation WHERE op_id=p_op;
 IF NOT FOUND THEN RETURN QUERY SELECT 'HOLD_UNKNOWN'::text,NULL::integer,NULL::text; RETURN; END IF;
 SELECT * INTO STRICT a FROM vdeploy.authorization WHERE auth_id=o.auth_id;
 SELECT * INTO STRICT ev FROM vdeploy.evidence WHERE evidence_digest=o.evidence_digest;
 SELECT * INTO STRICT svc FROM vdeploy.service WHERE service_key=o.service_key AND environment=o.environment;
 IF (o.auth_id,o.epoch_id,o.service_key,o.environment,o.sha,o.evidence_digest,
     ev.governance_digest,o.generation)
    IS DISTINCT FROM (p_auth,p_epoch,p_service,p_env,p_sha,p_native_digest,
     p_governance_digest,p_generation)
 THEN RETURN QUERY SELECT 'HOLD_BINDING_MISMATCH'::text,NULL::integer,NULL::text; RETURN; END IF;
 FOR e IN SELECT * FROM vdeploy.operation_event WHERE op_id=p_op ORDER BY seq LOOP
   n:=n+1;
   IF e.seq<>n OR e.prev_hash<>prev
      OR e.event_hash<>encode(sha256(vdeploy._event_bytes_v2(e)),'hex')
      OR e.operation_binding->>'epoch_id' IS DISTINCT FROM o.epoch_id::text
      OR e.operation_binding->>'auth_id' IS DISTINCT FROM o.auth_id
      OR e.operation_binding->>'generation' IS DISTINCT FROM o.generation::text
      OR e.operation_binding->>'service_key' IS DISTINCT FROM o.service_key
      OR e.operation_binding->>'environment' IS DISTINCT FROM o.environment
      OR e.operation_binding->>'sha' IS DISTINCT FROM o.sha
      OR e.operation_binding->>'evidence_digest' IS DISTINCT FROM o.evidence_digest
      OR e.operation_binding->>'governance_digest' IS DISTINCT FROM ev.governance_digest
      OR e.operation_binding->>'db_system_identifier' IS DISTINCT FROM ep.db_system_identifier::text
      OR e.operation_binding->>'provider_service_id' IS DISTINCT FROM svc.provider_service_id
      OR e.operation_binding->>'owner_comment_id' IS DISTINCT FROM a.owner_comment_id::text
      OR e.operation_binding->>'owner_actor' IS DISTINCT FROM a.owner_actor
      OR e.operation_binding->>'state' IS DISTINCT FROM e.to_state
      OR e.from_state IS DISTINCT FROM last_state
   THEN RETURN QUERY SELECT 'HOLD_RECEIPT_INVALID'::text,NULL::integer,NULL::text; RETURN; END IF;
   prev:=e.event_hash; last_state:=e.to_state;
   last_stop:=e.operation_binding->>'stop_requested';
   last_provider:=e.operation_binding->>'provider_deploy_id';
 END LOOP;
 IF n=0 OR last_state IS DISTINCT FROM o.state
    OR last_stop IS DISTINCT FROM o.stop_requested::text
    OR last_provider IS DISTINCT FROM o.provider_deploy_id
 THEN RETURN QUERY SELECT 'HOLD_RECEIPT_INVALID'::text,NULL::integer,NULL::text; RETURN; END IF;
 RETURN QUERY SELECT 'LAB_SCHEMA_RECEIPT_MATCH'::text,n,prev;
END $$;
CREATE OR REPLACE VIEW vdeploy.r3b_schema_status WITH (security_barrier) AS
 SELECT 'R3B_SCHEMA_REVISION_2'::text AS revision,false AS admission_enabled,false AS live_trigger_enabled;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA vdeploy
 FROM PUBLIC,vdeploy_admit,vdeploy_ingest,vdeploy_reconcile,vdeploy_reader;
GRANT EXECUTE ON FUNCTION vdeploy.inspect_lab_receipt(uuid,text,uuid,text,text,text,text,text,bigint,bigint) TO vdeploy_reader;
RESET ROLE;
COMMIT;
