BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::integer <> 180007 OR current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes' THEN RAISE EXCEPTION 'R4_DISPOSABLE_ONLY'; END IF;
END $$;
CREATE TABLE r4_lab.identity_fence (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 database_identity text NOT NULL,
 epoch uuid NOT NULL,
 incarnation uuid NOT NULL,
 checkpoint bigint NOT NULL CHECK(checkpoint>0)
);
ALTER TABLE r4_lab.identity_fence OWNER TO r4_lab_owner;
REVOKE ALL ON r4_lab.identity_fence FROM PUBLIC,r4_lab_admitter,r4_lab_registrar;
CREATE FUNCTION r4_lab.lock_identity(p_database text,p_epoch uuid,p_incarnation uuid,p_checkpoint bigint)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE f r4_lab.identity_fence%ROWTYPE;
BEGIN
 IF current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes' OR current_setting('transaction_isolation') <> 'read committed' THEN RAISE EXCEPTION 'R4_IDENTITY_HOLD'; END IF;
 SELECT * INTO STRICT f FROM r4_lab.identity_fence WHERE singleton FOR UPDATE;
 IF f.database_identity IS DISTINCT FROM r4_lab.database_identity()
 OR f.database_identity IS DISTINCT FROM p_database OR f.epoch IS DISTINCT FROM p_epoch
 OR f.incarnation IS DISTINCT FROM p_incarnation OR f.checkpoint IS DISTINCT FROM p_checkpoint
 THEN RAISE EXCEPTION 'R4_IDENTITY_HOLD'; END IF;
END $$;
ALTER FUNCTION r4_lab.lock_identity(text,uuid,uuid,bigint) OWNER TO r4_lab_owner;
REVOKE ALL ON FUNCTION r4_lab.lock_identity(text,uuid,uuid,bigint) FROM PUBLIC,r4_lab_admitter,r4_lab_registrar;
-- Local lock primitive only. External checkpoint freshness and atomic registration
-- integration are not established. No runtime grants or seed identity.
COMMIT;
