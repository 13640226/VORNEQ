-- R3-C: synthetic disposable authority; no hosted provisioning or live trigger.
\set ON_ERROR_STOP on
BEGIN;
DO $guard$
BEGIN
 IF current_database()<>'lab' OR session_user<>'postgres'
 OR current_setting('vdeploy.r3c_lab_mode',true) IS DISTINCT FROM 'R3C_DISPOSABLE_ONLY'
 OR current_setting('server_version_num')<>'180007'
 OR current_setting('server_encoding')<>'UTF8'
 OR current_setting('fsync')<>'on' OR current_setting('synchronous_commit')<>'on'
 OR current_setting('full_page_writes')<>'on'
 THEN RAISE EXCEPTION 'R3C_DISPOSABLE_DB_REQUIRED'; END IF;
END $guard$;
SET LOCAL ROLE vdeploy_owner;
LOCK TABLE vdeploy.stage,vdeploy.service,vdeploy.authority_epoch,vdeploy.generation_counter,
 vdeploy.evidence,vdeploy.authorization,vdeploy.revocation,vdeploy.operation,vdeploy.operation_event IN ACCESS EXCLUSIVE MODE;
DO $guard$
BEGIN
 IF (SELECT stage FROM vdeploy.stage) IS DISTINCT FROM 'R3-B'
 OR (SELECT revision FROM vdeploy.r3b_schema_status) IS DISTINCT FROM 'R3B_SCHEMA_REVISION_2'
 OR EXISTS(SELECT FROM vdeploy.service) OR EXISTS(SELECT FROM vdeploy.authority_epoch)
 OR EXISTS(SELECT FROM vdeploy.generation_counter) OR EXISTS(SELECT FROM vdeploy.evidence)
 OR EXISTS(SELECT FROM vdeploy.authorization) OR EXISTS(SELECT FROM vdeploy.revocation)
 OR EXISTS(SELECT FROM vdeploy.operation) OR EXISTS(SELECT FROM vdeploy.operation_event)
 THEN RAISE EXCEPTION 'R3C_REFUSE_NONEMPTY_OR_WRONG_STAGE'; END IF;
END $guard$;
ALTER TABLE vdeploy.stage DROP CONSTRAINT r3b_stage_only;
DROP TRIGGER r3b_stage_immutable ON vdeploy.stage;
UPDATE vdeploy.stage SET stage='R3-C';
ALTER TABLE vdeploy.stage ADD CONSTRAINT r3c_stage_only CHECK(stage='R3-C');
CREATE TRIGGER r3b_stage_immutable BEFORE UPDATE OR DELETE ON vdeploy.stage
 FOR EACH ROW EXECUTE FUNCTION vdeploy.reject_mutation();
-- The external witness supports one irreversible slot in this LAB. No rearm.
ALTER TABLE vdeploy.authorization ADD COLUMN reserved_op_id uuid NOT NULL UNIQUE,
 ADD COLUMN anchor_head text NOT NULL UNIQUE CHECK(anchor_head ~ '^[0-9a-f]{64}$'),
 ADD COLUMN anchor_binding_digest text NOT NULL CHECK(anchor_binding_digest ~ '^[0-9a-f]{64}$'),
 ADD CONSTRAINT r3c_operation_binding UNIQUE(auth_id,reserved_op_id),
 ADD CONSTRAINT r3c_single_slot UNIQUE(epoch_id,service_key,environment);
ALTER TABLE vdeploy.operation ADD CONSTRAINT r3c_reserved_operation_fk
 FOREIGN KEY(auth_id,op_id) REFERENCES vdeploy.authorization(auth_id,reserved_op_id);
ALTER TABLE vdeploy.revocation ADD COLUMN observation_digest text NOT NULL CHECK(observation_digest ~ '^[0-9a-f]{64}$'),
 ADD COLUMN observed_at timestamptz NOT NULL,
 ADD CONSTRAINT r3c_revocation_comment_positive CHECK(owner_comment_id>0);
-- Seed only the reference state, not authorization or receipts.
INSERT INTO vdeploy.authority_epoch(epoch_id,db_system_identifier,reason)
 SELECT gen_random_uuid(),system_identifier,'R3C synthetic disposable epoch' FROM pg_catalog.pg_control_system();
INSERT INTO vdeploy.generation_counter(epoch_id,last_generation)
 SELECT epoch_id,0 FROM vdeploy.authority_epoch WHERE is_current;
INSERT INTO vdeploy.service VALUES('image-worker','lab','synthetic-r3c');

CREATE FUNCTION vdeploy._r3c_authority() RETURNS vdeploy.authority_epoch
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ep vdeploy.authority_epoch%ROWTYPE;
BEGIN
 IF current_database()<>'lab' OR current_setting('server_version_num')<>'180007'
 OR current_setting('server_encoding')<>'UTF8' OR current_setting('fsync')<>'on'
 OR current_setting('synchronous_commit')<>'on' OR current_setting('full_page_writes')<>'on'
 OR (SELECT stage FROM vdeploy.stage) IS DISTINCT FROM 'R3-C'
 THEN RAISE EXCEPTION 'R3C_AUTHORITY_HOLD'; END IF;
 SELECT * INTO STRICT ep FROM vdeploy.authority_epoch WHERE is_current;
 IF ep.db_system_identifier IS DISTINCT FROM (SELECT system_identifier FROM pg_catalog.pg_control_system())
 THEN RAISE EXCEPTION 'R3C_DATABASE_IDENTITY_HOLD'; END IF;
 RETURN ep;
END $$;

CREATE FUNCTION vdeploy.lab_context() RETURNS TABLE(epoch_id uuid,system_id bigint,observed_at timestamptz)
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ep vdeploy.authority_epoch%ROWTYPE;
BEGIN
 IF session_user<>'vdeploy_reader' THEN RAISE EXCEPTION 'R3C_READER_REQUIRED' USING ERRCODE='42501'; END IF;
 ep:=vdeploy._r3c_authority();
 RETURN QUERY SELECT ep.epoch_id,ep.db_system_identifier,clock_timestamp();
END $$;

-- Trust boundary: only the authenticated bridge role may assert a verified
-- witness reservation. SQL binds the proof but cannot authenticate HMAC or
-- the external witness directly. Compromise of ingest is outside this LAB ACL.
CREATE FUNCTION vdeploy.register_reserved_lab(p_auth text,p_comment bigint,p_op uuid,p_epoch uuid,p_system bigint,
 p_sha text,p_json text,p_governance text,p_observed timestamptz,p_issued timestamptz,p_head text,p_proof text)
 RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ep vdeploy.authority_epoch%ROWTYPE; nd text; n timestamptz;
BEGIN
 IF session_user<>'vdeploy_ingest' THEN RAISE EXCEPTION 'R3C_INGEST_REQUIRED' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM vdeploy.service WHERE service_key='image-worker' AND environment='lab' FOR UPDATE;
 ep:=vdeploy._r3c_authority(); n:=clock_timestamp();
 IF p_epoch IS DISTINCT FROM ep.epoch_id OR p_system IS DISTINCT FROM ep.db_system_identifier
 OR p_op IS NULL OR p_comment IS NULL OR p_comment<=0
 OR p_observed IS NULL OR p_observed>n OR p_observed<n-interval '60 seconds'
 OR p_issued IS NULL OR p_issued>n OR p_issued<=n-interval '30 minutes'
 OR p_sha IS NULL OR p_sha !~ '^[0-9a-f]{40}$'
 OR p_json IS NULL OR octet_length(p_json)>262144
 OR p_governance IS DISTINCT FROM encode(sha256(convert_to(p_json,'UTF8')),'hex')
 OR p_json::jsonb->>'service' IS DISTINCT FROM 'srv-dc0gruuk1f9s739482p0'
 OR p_json::jsonb->>'sha' IS DISTINCT FROM p_sha
 OR (p_json::jsonb->>'observed_at')::timestamptz IS DISTINCT FROM p_observed
 OR p_head IS NULL OR p_head !~ '^[0-9a-f]{64}$' OR p_proof IS NULL OR p_proof !~ '^[0-9a-f]{64}$'
 THEN RAISE EXCEPTION 'R3C_BINDING_OR_FRESHNESS_HOLD'; END IF;
 nd:=encode(sha256(convert_to('vorneq.deploy.evidence.v1|'||p_json,'UTF8')),'hex');
 INSERT INTO vdeploy.evidence(evidence_digest,service_key,environment,sha,observed_at,source,canonical_json,ingested_by,governance_digest)
 VALUES(nd,'image-worker','lab',p_sha,p_observed,'synthetic-lab',p_json,session_user,p_governance);
 INSERT INTO vdeploy.authorization(auth_id,owner_comment_id,owner_actor,service_key,environment,sha,evidence_digest,
 issued_at,expires_at,epoch_id,reserved_op_id,anchor_head,anchor_binding_digest)
 VALUES(p_auth,p_comment,'13640226','image-worker','lab',p_sha,nd,p_issued,p_issued+interval '30 minutes',
 ep.epoch_id,p_op,p_head,p_proof);
 RETURN nd;
END $$;

CREATE FUNCTION vdeploy.admit_reserved_lab(p_auth text,p_op uuid,p_head text,p_proof text)
 RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE a vdeploy.authorization%ROWTYPE; ep vdeploy.authority_epoch%ROWTYPE; g bigint; n timestamptz;
BEGIN
 IF session_user<>'vdeploy_admit' THEN RAISE EXCEPTION 'R3C_ADMIT_REQUIRED' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM vdeploy.service WHERE service_key='image-worker' AND environment='lab' FOR UPDATE;
 SELECT * INTO STRICT a FROM vdeploy.authorization WHERE auth_id=p_auth FOR UPDATE;
 ep:=vdeploy._r3c_authority(); n:=clock_timestamp();
 IF a.epoch_id IS DISTINCT FROM ep.epoch_id OR a.reserved_op_id IS DISTINCT FROM p_op
 OR a.anchor_head IS DISTINCT FROM p_head OR a.anchor_binding_digest IS DISTINCT FROM p_proof
 OR a.expires_at<=n OR a.issued_at>n
 OR NOT EXISTS(SELECT FROM vdeploy.evidence WHERE evidence_digest=a.evidence_digest
     AND observed_at BETWEEN n-interval '60 seconds' AND n)
 OR EXISTS(SELECT FROM vdeploy.revocation WHERE auth_id=p_auth)
 OR EXISTS(SELECT FROM vdeploy.operation WHERE auth_id=p_auth OR (service_key=a.service_key AND environment=a.environment))
 THEN RAISE EXCEPTION 'R3C_ADMISSION_HOLD'; END IF;
 UPDATE vdeploy.generation_counter SET last_generation=last_generation+1 WHERE epoch_id=ep.epoch_id
 RETURNING last_generation INTO STRICT g;
 INSERT INTO vdeploy.operation(op_id,epoch_id,generation,auth_id,service_key,environment,sha,evidence_digest,state)
 VALUES(p_op,ep.epoch_id,g,p_auth,a.service_key,a.environment,a.sha,a.evidence_digest,'ADMITTED');
 PERFORM vdeploy._append_event(p_op,NULL,'ADMITTED','LAB_ADMISSION','witness-first synthetic admission',a.evidence_digest);
 RETURN g;
END $$;

CREATE FUNCTION vdeploy.record_lab_intent(p_auth text,p_op uuid,p_generation bigint)
 RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE a vdeploy.authorization%ROWTYPE; o vdeploy.operation%ROWTYPE; ep vdeploy.authority_epoch%ROWTYPE; n timestamptz;
BEGIN
 IF session_user<>'vdeploy_admit' THEN RAISE EXCEPTION 'R3C_ADMIT_REQUIRED' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM vdeploy.service WHERE service_key='image-worker' AND environment='lab' FOR UPDATE;
 SELECT * INTO STRICT a FROM vdeploy.authorization WHERE auth_id=p_auth FOR UPDATE;
 SELECT * INTO STRICT o FROM vdeploy.operation WHERE op_id=p_op AND auth_id=p_auth FOR UPDATE;
 ep:=vdeploy._r3c_authority(); n:=clock_timestamp();
 IF o.epoch_id IS DISTINCT FROM ep.epoch_id OR o.generation IS DISTINCT FROM p_generation
 OR o.state<>'ADMITTED' OR o.stop_requested OR a.expires_at<=n
 OR NOT EXISTS(SELECT FROM vdeploy.evidence WHERE evidence_digest=a.evidence_digest
     AND observed_at BETWEEN n-interval '60 seconds' AND n)
 OR EXISTS(SELECT FROM vdeploy.revocation WHERE auth_id=p_auth)
 THEN RAISE EXCEPTION 'R3C_INTENT_HOLD'; END IF;
 PERFORM set_config('vdeploy.in_transition','on',true);
 UPDATE vdeploy.operation SET state='SEND_INTENT' WHERE op_id=p_op;
 PERFORM vdeploy._append_event(p_op,'ADMITTED','SEND_INTENT','SYNTHETIC_INTENT','no external send capability',a.evidence_digest);
 PERFORM set_config('vdeploy.in_transition','off',true);
 RETURN 'LAB_SEND_INTENT_ONLY';
END $$;

CREATE FUNCTION vdeploy.record_lab_revocation(p_auth text,p_comment bigint,p_issued timestamptz,p_observed timestamptz,p_proof text)
 RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE a vdeploy.authorization%ROWTYPE; o vdeploy.operation%ROWTYPE; ep vdeploy.authority_epoch%ROWTYPE; n timestamptz; target text;
BEGIN
 IF session_user<>'vdeploy_ingest' THEN RAISE EXCEPTION 'R3C_INGEST_REQUIRED' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM vdeploy.service WHERE service_key='image-worker' AND environment='lab' FOR UPDATE;
 SELECT * INTO STRICT a FROM vdeploy.authorization WHERE auth_id=p_auth FOR UPDATE;
 ep:=vdeploy._r3c_authority(); n:=clock_timestamp();
 IF a.epoch_id IS DISTINCT FROM ep.epoch_id OR p_comment IS NULL OR p_comment<=0 OR p_comment=a.owner_comment_id
 OR p_issued IS NULL OR p_issued>n OR p_observed IS NULL OR p_observed>n OR p_observed<n-interval '60 seconds'
 OR p_proof IS NULL OR p_proof !~ '^[0-9a-f]{64}$'
 THEN RAISE EXCEPTION 'R3C_REVOCATION_HOLD'; END IF;
 INSERT INTO vdeploy.revocation(auth_id,owner_comment_id,issued_at,observed_at,observation_digest)
 VALUES(p_auth,p_comment,p_issued,p_observed,p_proof);
 SELECT * INTO o FROM vdeploy.operation WHERE auth_id=p_auth FOR UPDATE;
 IF NOT FOUND THEN RETURN 'REVOKED_BEFORE_ADMISSION'; END IF;
 IF o.state='ADMITTED' THEN target:='RELEASED_NOT_SENT';
 ELSIF o.state='SEND_INTENT' THEN target:='RECONCILIATION_REQUIRED';
 ELSE RAISE EXCEPTION 'R3C_REVOCATION_ALREADY_RECORDED_OR_STATE_HOLD'; END IF;
 PERFORM set_config('vdeploy.in_transition','on',true);
 UPDATE vdeploy.operation SET state=target,stop_requested=true WHERE op_id=o.op_id;
 PERFORM vdeploy._append_event(o.op_id,o.state,target,'LAB_REVOCATION',p_proof,a.evidence_digest);
 PERFORM set_config('vdeploy.in_transition','off',true);
 RETURN target;
END $$;

CREATE FUNCTION vdeploy.inspect_lab_reservation(p_auth text,p_op uuid)
 RETURNS TABLE(anchor_head text,anchor_binding_digest text,owner_comment_id bigint)
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF session_user<>'vdeploy_reader' THEN RAISE EXCEPTION 'R3C_READER_REQUIRED' USING ERRCODE='42501'; END IF;
 RETURN QUERY SELECT a.anchor_head,a.anchor_binding_digest,a.owner_comment_id
 FROM vdeploy.authorization a WHERE a.auth_id=p_auth AND a.reserved_op_id=p_op;
END $$;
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
      'reserved_op_id', a.reserved_op_id::text, 'anchor_head', a.anchor_head,
      'anchor_binding_digest', a.anchor_binding_digest,
      'issued_at', to_char(a.issued_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'expires_at', to_char(a.expires_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'evidence_observed_at', to_char(ev.observed_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
  NEW.event_hash := encode(sha256(vdeploy._event_bytes_v2(NEW)), 'hex');
  RETURN NEW;
END $$;


CREATE OR REPLACE FUNCTION vdeploy.inspect_lab_receipt(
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
    OR (SELECT stage FROM vdeploy.stage) IS DISTINCT FROM 'R3-C'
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
      OR e.operation_binding->>'reserved_op_id' IS DISTINCT FROM a.reserved_op_id::text
      OR e.operation_binding->>'anchor_head' IS DISTINCT FROM a.anchor_head
      OR e.operation_binding->>'anchor_binding_digest' IS DISTINCT FROM a.anchor_binding_digest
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

-- Legacy and live functions stay revoked. Only exact connection role can call.
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA vdeploy FROM PUBLIC,vdeploy_admit,vdeploy_ingest,vdeploy_reconcile,vdeploy_reader;
GRANT EXECUTE ON FUNCTION vdeploy.lab_context(),vdeploy.inspect_lab_reservation(text,uuid),
 vdeploy.inspect_lab_receipt(uuid,text,uuid,text,text,text,text,text,bigint,bigint) TO vdeploy_reader;
GRANT EXECUTE ON FUNCTION vdeploy.register_reserved_lab(text,bigint,uuid,uuid,bigint,text,text,text,timestamptz,timestamptz,text,text),
 vdeploy.record_lab_revocation(text,bigint,timestamptz,timestamptz,text) TO vdeploy_ingest;
GRANT EXECUTE ON FUNCTION vdeploy.admit_reserved_lab(text,uuid,text,text),vdeploy.record_lab_intent(text,uuid,bigint) TO vdeploy_admit;
CREATE VIEW vdeploy.r3c_lab_status WITH(security_barrier) AS
 SELECT 'R3C_SYNTHETIC_ONLY'::text AS revision,false AS live_trigger_enabled,false AS paid_enabled;
GRANT SELECT ON vdeploy.r3c_lab_status TO vdeploy_reader;
RESET ROLE;
COMMIT;
