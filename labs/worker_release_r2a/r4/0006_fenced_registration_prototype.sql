BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::integer <> 180007 OR current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes' THEN RAISE EXCEPTION 'R4_DISPOSABLE_ONLY'; END IF;
END $$;
CREATE FUNCTION r4_lab.register_fenced(p r4_lab.authorization,p_incarnation uuid,p_checkpoint bigint)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 PERFORM r4_lab.lock_identity(p.database_identity,p.epoch,p_incarnation,p_checkpoint);
 PERFORM r4_lab.register_verified(p);
END $$;
ALTER FUNCTION r4_lab.register_fenced(r4_lab.authorization,uuid,bigint) OWNER TO r4_lab_owner;
REVOKE ALL ON FUNCTION r4_lab.register_fenced(r4_lab.authorization,uuid,bigint) FROM PUBLIC,r4_lab_admitter,r4_lab_registrar;
-- No runtime grant: external freshness, signature verification and coordinator
-- authentication remain outside this local transactional prototype.
COMMIT;
