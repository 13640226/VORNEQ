-- R3-B initial native schema qualification. NOT an application migration.
-- Execute only after the canonical R2-A schema in a fresh disposable PG18.7
-- cluster. Irreversible forward migration; no hosted provisioning or trigger.
\set ON_ERROR_STOP on
BEGIN;
DO $guard$
BEGIN
  IF current_database() <> 'lab'
     OR current_setting('vdeploy.r3b_lab_mode', true) IS DISTINCT FROM 'R3B_DISPOSABLE_ONLY'
     OR current_setting('server_version_num') <> '180007'
     OR current_setting('server_encoding') <> 'UTF8'
     OR current_setting('fsync') <> 'on'
     OR current_setting('synchronous_commit') <> 'on'
     OR current_setting('full_page_writes') <> 'on'
     OR session_user <> 'postgres'
     OR to_regnamespace('vdeploy') IS NULL
  THEN RAISE EXCEPTION 'R3B_DISPOSABLE_DB_REQUIRED'; END IF;
END
$guard$;
SET LOCAL ROLE vdeploy_owner;
-- Require a genuinely uninitialized authority, not a restored receipt store.
LOCK TABLE vdeploy.authority_epoch, vdeploy.generation_counter, vdeploy.service,
           vdeploy.evidence, vdeploy.authorization, vdeploy.revocation,
           vdeploy.operation, vdeploy.operation_event IN ACCESS EXCLUSIVE MODE;
DO $guard$
BEGIN
  IF EXISTS (SELECT FROM vdeploy.authority_epoch)
     OR EXISTS (SELECT FROM vdeploy.generation_counter)
     OR EXISTS (SELECT FROM vdeploy.service)
     OR EXISTS (SELECT FROM vdeploy.evidence)
     OR EXISTS (SELECT FROM vdeploy.authorization)
     OR EXISTS (SELECT FROM vdeploy.revocation)
     OR EXISTS (SELECT FROM vdeploy.operation)
     OR EXISTS (SELECT FROM vdeploy.operation_event)
     OR (SELECT stage FROM vdeploy.stage) IS DISTINCT FROM 'R2-A'
  THEN RAISE EXCEPTION 'R3B_REFUSE_NONEMPTY_OR_WRONG_STAGE'; END IF;
END
$guard$;

-- No native admission, transition, unverified ingestion or old unknown-commit
-- readback is exposed during this schema-only stage. R3-C needs a reviewed
-- authenticated observer + reservation contract; no implicit enable path.
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA vdeploy
  FROM PUBLIC, vdeploy_admit, vdeploy_ingest, vdeploy_reconcile, vdeploy_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA vdeploy
  FROM PUBLIC, vdeploy_admit, vdeploy_ingest, vdeploy_reconcile, vdeploy_reader;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA vdeploy
  FROM PUBLIC, vdeploy_admit, vdeploy_ingest, vdeploy_reconcile, vdeploy_reader;
GRANT SELECT ON vdeploy.operation_status TO vdeploy_reader;

-- Same authorization and operation tables, no second consumption/barrier.
-- Match the existing governance ID grammar (not its provenance verification).
ALTER TABLE vdeploy.authorization DROP CONSTRAINT authorization_auth_id_check;
ALTER TABLE vdeploy.authorization ADD CONSTRAINT authorization_auth_id_check
  CHECK (auth_id ~ '^[A-Za-z0-9][A-Za-z0-9._-]{2,79}$');
ALTER TABLE vdeploy.authorization ADD CONSTRAINT authorization_epoch_binding
  UNIQUE (auth_id, epoch_id, service_key, environment, sha, evidence_digest);
DO $fk$
DECLARE old_fk name;
BEGIN
  SELECT conname INTO STRICT old_fk FROM pg_catalog.pg_constraint
   WHERE conrelid = 'vdeploy.operation'::regclass
     AND confrelid = 'vdeploy.authorization'::regclass AND contype = 'f';
  EXECUTE format('ALTER TABLE vdeploy.operation DROP CONSTRAINT %I', old_fk);
END
$fk$;
ALTER TABLE vdeploy.operation ADD CONSTRAINT operation_authorization_epoch_binding
  FOREIGN KEY (auth_id, epoch_id, service_key, environment, sha, evidence_digest)
  REFERENCES vdeploy.authorization (auth_id, epoch_id, service_key, environment, sha, evidence_digest);

-- Full-field event hash version 2. Store the immutable-at-insert projection,
-- including the mutable operation flags at the event boundary. JSONB arrays
-- distinguish NULL, empty text, field boundaries and types. Serialization
-- is PostgreSQL 18.7 UTF-8 jsonb::text; timestamp strings explicitly UTC.
-- Every event has an ordered predecessor within its own operation.
ALTER TABLE vdeploy.operation_event
  ADD COLUMN hash_version smallint NOT NULL DEFAULT 2 CHECK (hash_version = 2),
  ADD COLUMN operation_binding jsonb NOT NULL,
  ADD CONSTRAINT operation_event_hash_format CHECK (
     prev_hash ~ '^[0-9a-f]{64}$' AND event_hash ~ '^[0-9a-f]{64}$'),
  ADD CONSTRAINT operation_event_seq_positive CHECK (seq > 0);

CREATE FUNCTION vdeploy._event_bytes_v2(e vdeploy.operation_event)
RETURNS bytea LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $$
 SELECT convert_to(jsonb_build_array(
    'vorneq.deploy.event.v2', (e).hash_version, (e).event_id, (e).op_id::text,
    (e).seq, (e).from_state, (e).to_state, (e).kind, (e).actor::text, (e).reason,
    (e).evidence_digest, (e).prev_hash,
    to_char((e).recorded_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    (e).operation_binding)::text, 'UTF8')
$$;

CREATE FUNCTION vdeploy._seal_event_v2()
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
      'evidence_digest', o.evidence_digest, 'state', o.state,
      'stop_requested', o.stop_requested, 'provider_deploy_id', o.provider_deploy_id,
      'admitted_at', to_char(o.admitted_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'owner_comment_id', a.owner_comment_id, 'owner_actor', a.owner_actor,
      'issued_at', to_char(a.issued_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'expires_at', to_char(a.expires_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'evidence_observed_at', to_char(ev.observed_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
  NEW.event_hash := encode(sha256(vdeploy._event_bytes_v2(NEW)), 'hex');
  RETURN NEW;
END $$;
CREATE TRIGGER seal_event_v2 BEFORE INSERT ON vdeploy.operation_event
  FOR EACH ROW EXECUTE FUNCTION vdeploy._seal_event_v2();

CREATE OR REPLACE FUNCTION vdeploy._append_event(
    p_op uuid, p_from text, p_to text, p_kind text, p_reason text, p_evd text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  -- Seal trigger acquires the operation row lock, allocates sequence and
  -- derives actor, timestamp, binding, predecessor and digest.
  INSERT INTO vdeploy.operation_event
    (op_id, seq, from_state, to_state, kind, actor, reason, evidence_digest, prev_hash, event_hash)
  VALUES (p_op, 0, p_from, p_to, p_kind, session_user, p_reason, p_evd, repeat('0',64), repeat('0',64));
END $$;

-- Distinct, read-only qualification metadata; not authorization to enable.
CREATE VIEW vdeploy.r3b_schema_status WITH (security_barrier) AS
 SELECT 'R3B_SCHEMA_REVISION_1'::text AS revision,
        false AS admission_enabled, false AS live_trigger_enabled;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA vdeploy
  FROM PUBLIC, vdeploy_admit, vdeploy_ingest, vdeploy_reconcile, vdeploy_reader;
GRANT SELECT ON vdeploy.r3b_schema_status TO vdeploy_reader;
RESET ROLE;
COMMIT;
