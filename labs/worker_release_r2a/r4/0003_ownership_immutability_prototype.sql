-- Disposable prototype; authenticated registration remains fail-closed.
BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::integer <> 180007
 OR current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes'
 THEN RAISE EXCEPTION 'R4_DISPOSABLE_ONLY'; END IF;
END $$;
CREATE ROLE r4_lab_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE r4_lab_registrar NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER SCHEMA r4_lab OWNER TO r4_lab_owner;
ALTER TABLE r4_lab.barrier OWNER TO r4_lab_owner;
ALTER TABLE r4_lab.authorization OWNER TO r4_lab_owner;
ALTER TABLE r4_lab.consumption OWNER TO r4_lab_owner;
ALTER TABLE r4_lab.receipt OWNER TO r4_lab_owner;
ALTER FUNCTION r4_lab.admit(text,uuid,uuid,text,text) OWNER TO r4_lab_owner;
CREATE FUNCTION r4_lab.reject_history_mutation() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN
 RAISE EXCEPTION 'R4_APPEND_ONLY_HISTORY';
END $$;
ALTER FUNCTION r4_lab.reject_history_mutation() OWNER TO r4_lab_owner;
REVOKE ALL ON FUNCTION r4_lab.reject_history_mutation() FROM PUBLIC;
CREATE TRIGGER authorization_immutable BEFORE UPDATE OR DELETE OR TRUNCATE
 ON r4_lab.authorization FOR EACH STATEMENT EXECUTE FUNCTION r4_lab.reject_history_mutation();
CREATE TRIGGER consumption_immutable BEFORE UPDATE OR DELETE OR TRUNCATE
 ON r4_lab.consumption FOR EACH STATEMENT EXECUTE FUNCTION r4_lab.reject_history_mutation();
CREATE TRIGGER receipt_immutable BEFORE UPDATE OR DELETE OR TRUNCATE
 ON r4_lab.receipt FOR EACH STATEMENT EXECUTE FUNCTION r4_lab.reject_history_mutation();
ALTER TABLE r4_lab.authorization ENABLE ALWAYS TRIGGER authorization_immutable;
ALTER TABLE r4_lab.consumption ENABLE ALWAYS TRIGGER consumption_immutable;
ALTER TABLE r4_lab.receipt ENABLE ALWAYS TRIGGER receipt_immutable;
REVOKE ALL ON ALL TABLES IN SCHEMA r4_lab FROM PUBLIC,r4_lab_admitter,r4_lab_registrar;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA r4_lab FROM PUBLIC,r4_lab_admitter,r4_lab_registrar;
-- Fail closed until signed registration, trusted key provisioning and exact
-- database identity binding are implemented. No runtime registration grant.
-- Owner/superuser remain trusted administrative principals; triggers do not
-- establish protection against a malicious database administrator.
REVOKE EXECUTE ON FUNCTION r4_lab.admit(text,uuid,uuid,text,text) FROM r4_lab_admitter;
COMMIT;
