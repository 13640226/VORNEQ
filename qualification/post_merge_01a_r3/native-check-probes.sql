-- Only disposable synthetic databases; transaction always rolls back.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout = '30s';
-- Exercise precisely the logical-column identity rule with a dropped slot,
-- a compact equivalent table, and a genuinely reordered negative control.
CREATE TEMP TABLE r3_slot_original (a integer, removed text, b varchar(12));
ALTER TABLE r3_slot_original DROP COLUMN removed;
CREATE TEMP TABLE r3_slot_compact (a integer,b varchar(12));
CREATE TEMP TABLE r3_slot_reordered (b varchar(12),a integer);
DO $column_probe$
DECLARE original jsonb; compact jsonb; reordered jsonb;
BEGIN
  SELECT jsonb_agg(jsonb_build_array(attname,format_type(atttypid,atttypmod)) ORDER BY attnum) INTO original
  FROM pg_attribute WHERE attrelid='pg_temp.r3_slot_original'::regclass AND attnum>0 AND NOT attisdropped;
  SELECT jsonb_agg(jsonb_build_array(attname,format_type(atttypid,atttypmod)) ORDER BY attnum) INTO compact
  FROM pg_attribute WHERE attrelid='pg_temp.r3_slot_compact'::regclass AND attnum>0 AND NOT attisdropped;
  SELECT jsonb_agg(jsonb_build_array(attname,format_type(atttypid,atttypmod)) ORDER BY attnum) INTO reordered
  FROM pg_attribute WHERE attrelid='pg_temp.r3_slot_reordered'::regclass AND attnum>0 AND NOT attisdropped;
  IF original IS DISTINCT FROM compact OR original IS NOT DISTINCT FROM reordered
     OR (SELECT attnum FROM pg_attribute WHERE attrelid='pg_temp.r3_slot_original'::regclass AND attname='b')
      = (SELECT attnum FROM pg_attribute WHERE attrelid='pg_temp.r3_slot_compact'::regclass AND attname='b')
  THEN RAISE EXCEPTION 'logical column identity positive/negative control failed'; END IF;
  RAISE NOTICE 'R3_LOGICAL_COLUMN_POSITIVE_NEGATIVE % PASS',current_database();
END
$column_probe$;
DO $body$
DECLARE
  spec record; c record; v text; lease timestamp with time zone; worker text;
  accepted boolean; expected boolean; failed_constraint text;
  coltype text; defs text; probe_count integer:=0; checked_count integer:=0;
BEGIN
  IF current_database() NOT IN ('vorneq','restore_app','vorneq_ai_ledger','restore_ledger')
     OR current_setting('server_version_num') <> '180007'
     OR current_user <> 'vorneq' THEN
    RAISE EXCEPTION 'invalid synthetic probe identity';
  END IF;
  FOR spec IN SELECT * FROM (VALUES
    ('ai_chatjob_ledger_state_valid','ledger_state',ARRAY['none','reserving','reserved','finalized','uncertain','released','unacknowledged']),
    ('ai_chatjob_running_has_lease','status',ARRAY['queued','claimed','running','cancel_requested','completed','incomplete','cancelled','failed','uncertain']),
    ('ai_chatjob_status_valid','status',ARRAY['queued','claimed','running','cancel_requested','completed','incomplete','cancelled','failed','uncertain']),
    ('ai_image_ledger_state_valid','ledger_state',ARRAY['none','reserving','reserved','finalized','uncertain','released','refused','unacknowledged']),
    ('ai_msg_role_valid','role',ARRAY['user','assistant']),
    ('ai_msg_status_valid','status',ARRAY['pending','completed','insufficient_evidence','failed','uncertain']),
    ('ai_msg_feedback_rating_valid','rating',ARRAY['like','dislike']),
    ('core_synth_quarantine_valid_state','state',ARRAY['registered','held','reverted']),
    ('memory_consent_state_valid','state',ARRAY['not_granted','granted','revoked']),
    ('music_artifact_kind_valid','kind',ARRAY['midi','musicxml','v2json']),
    ('ai_ledger_res_environment','environment',ARRAY['staging','production']),
    ('ai_ledger_res_status_valid','status',ARRAY['reserved','finalized','uncertain']),
    ('ai_ledger_prod_img_state_valid','status',ARRAY['reserved','finalized','uncertain'])
  ) AS s(name,col,allowed)
  WHERE (name LIKE 'ai_ledger_%') = (current_database() IN ('vorneq_ai_ledger','restore_ledger'))
  LOOP
    SELECT k.oid,k.conrelid,k.conkey,k.convalidated,k.conenforced,pg_get_constraintdef(k.oid) AS definition
      INTO STRICT c FROM pg_constraint k JOIN pg_namespace n ON n.oid=k.connamespace
      WHERE n.nspname='public' AND k.contype='c' AND k.conname=spec.name;
    IF NOT c.convalidated OR NOT c.conenforced THEN
      RAISE EXCEPTION 'constraint not validated/enforced: %',spec.name;
    END IF;
    SELECT string_agg(format('%I %s',a.attname,format_type(a.atttypid,a.atttypmod)),', ' ORDER BY a.attnum)
      INTO defs FROM pg_attribute a WHERE a.attrelid=c.conrelid AND a.attnum=ANY(c.conkey) AND NOT a.attisdropped;
    IF defs IS NULL OR NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid=c.conrelid AND attnum=ANY(c.conkey) AND attname=spec.col) THEN
      RAISE EXCEPTION 'unexpected constraint columns: %',spec.name;
    END IF;
    EXECUTE format('CREATE TEMP TABLE r3_check_probe (%s, CONSTRAINT r3_native_check %s) ON COMMIT DROP',defs,c.definition);
    FOREACH v IN ARRAY spec.allowed || ARRAY['?','','é',NULL]::text[] LOOP
      IF spec.name='ai_chatjob_running_has_lease' THEN
        FOREACH lease IN ARRAY ARRAY[NULL::timestamptz,'2026-01-01T00:00:00Z'::timestamptz] LOOP
          FOREACH worker IN ARRAY ARRAY[NULL::text,'','worker'] LOOP
            expected := (v NOT IN ('claimed','running') OR (lease IS NOT NULL AND worker <> '')) IS NOT FALSE;
            accepted:=true;
            BEGIN
              EXECUTE 'INSERT INTO r3_check_probe(status,lease_until,worker_id) VALUES ($1,$2,$3)' USING v,lease,worker;
            EXCEPTION WHEN check_violation THEN
              GET STACKED DIAGNOSTICS failed_constraint=CONSTRAINT_NAME;
              IF failed_constraint<>'r3_native_check' THEN RAISE; END IF;
              accepted:=false;
            END;
            IF accepted IS DISTINCT FROM expected THEN RAISE EXCEPTION 'lease probe mismatch %',spec.name; END IF;
            probe_count:=probe_count+1;
          END LOOP;
        END LOOP;
      ELSE
        expected := (v=ANY(spec.allowed)) IS NOT FALSE;
        accepted:=true;
        BEGIN
          EXECUTE format('INSERT INTO r3_check_probe(%I) VALUES ($1)',spec.col) USING v;
        EXCEPTION WHEN check_violation THEN
          GET STACKED DIAGNOSTICS failed_constraint=CONSTRAINT_NAME;
          IF failed_constraint<>'r3_native_check' THEN RAISE; END IF;
          accepted:=false;
        END;
        IF accepted IS DISTINCT FROM expected THEN RAISE EXCEPTION 'enum probe mismatch %',spec.name; END IF;
        probe_count:=probe_count+1;
      END IF;
    END LOOP;
    DROP TABLE r3_check_probe;
    checked_count:=checked_count+1;
    RAISE NOTICE 'R3_NATIVE_CHECK % % PASS',current_database(),spec.name;
  END LOOP;
  IF checked_count <> (CASE WHEN current_database() IN ('vorneq_ai_ledger','restore_ledger') THEN 3 ELSE 10 END) THEN
    RAISE EXCEPTION 'unexpected probe inventory %',checked_count;
  END IF;
  IF current_database() IN ('vorneq_ai_ledger','restore_ledger') THEN
    -- Also exercise a genuine restored table, not a copied CHECK.
    IF (SELECT count(*) FROM ai_ledger_budgetaccount WHERE model_id='synthetic-r3-model' AND emergency_stop)<>1 THEN RAISE EXCEPTION 'seed missing'; END IF;
    BEGIN
      UPDATE ai_ledger_budgetaccount SET total_allowance_micro=0 WHERE model_id='synthetic-r3-model';
      RAISE EXCEPTION 'invalid financial update accepted';
    EXCEPTION WHEN check_violation THEN
      GET STACKED DIAGNOSTICS failed_constraint=CONSTRAINT_NAME;
      IF failed_constraint<>'ai_ledger_total_positive' THEN RAISE; END IF;
    END;
    UPDATE ai_ledger_budgetaccount SET safety_reserve_micro=10001 WHERE model_id='synthetic-r3-model';
    IF NOT FOUND THEN RAISE EXCEPTION 'valid financial update missing'; END IF;
    RAISE NOTICE 'R3_NATIVE_LEDGER_TABLE % PASS',current_database();
  END IF;
  RAISE NOTICE 'R3_NATIVE_PROBE_COUNT % constraints=% cases=% PASS',current_database(),checked_count,probe_count;
END
$body$;
ROLLBACK;
