#!/bin/bash
set -euo pipefail
test -z "$(docker port r4-db)"
admin() { docker exec -i r4-db psql -X -U postgres -d lab -v ON_ERROR_STOP=1 "$@"; }
admin <<'SQL'
CREATE ROLE r4_bridge_probe LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD 'r4-synthetic-bridge-only';
GRANT USAGE ON SCHEMA r4_lab TO r4_bridge_probe;
BEGIN;
SET LOCAL ROLE r4_lab_owner;
CREATE FUNCTION r4_lab.migration_acl_probe() RETURNS integer LANGUAGE sql AS 'SELECT 1';
RESET ROLE;
DO $$ BEGIN
 IF has_function_privilege('r4_bridge_probe','r4_lab.migration_acl_probe()','EXECUTE') THEN RAISE EXCEPTION 'NF51_PRECOMMIT_PUBLIC_EXPOSURE'; END IF;
END $$;
COMMIT;
SQL
docker exec -i -e PGPASSWORD=r4-synthetic-bridge-only r4-db psql -X -h 127.0.0.1 -U r4_bridge_probe -d lab -v ON_ERROR_STOP=1 <<'SQL'
DO $$ BEGIN
 IF session_user <> 'r4_bridge_probe' OR current_user <> session_user OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname=session_user AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)) THEN RAISE EXCEPTION 'BRIDGE_IDENTITY_INVALID'; END IF;
 IF has_function_privilege(current_user,'r4_lab.register_fenced(r4_lab.authorization,uuid,bigint)','EXECUTE') THEN RAISE EXCEPTION 'BRIDGE_PREMATURE_GRANT'; END IF;
 BEGIN
 PERFORM r4_lab.migration_acl_probe();
 RAISE EXCEPTION 'NF51_POSTCOMMIT_EXPOSURE';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END $$;
SELECT 'NF47_LIMITED_RESTRICTED_LOGIN_PASS';
SELECT 'NF51_LIMITED_PRE_POST_COMMIT_ACL_PASS';
SQL
admin -c 'DROP FUNCTION r4_lab.migration_acl_probe(); REVOKE USAGE ON SCHEMA r4_lab FROM r4_bridge_probe; DROP ROLE r4_bridge_probe;'
