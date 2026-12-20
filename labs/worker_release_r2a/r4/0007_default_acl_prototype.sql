BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::integer <> 180007 OR current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes' THEN RAISE EXCEPTION 'R4_DISPOSABLE_ONLY'; END IF;
END $$;
-- Global creator defaults: schema-specific REVOKE cannot cancel global PUBLIC defaults.
ALTER DEFAULT PRIVILEGES FOR ROLE r4_lab_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
COMMIT;
