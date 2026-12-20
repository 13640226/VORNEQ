\set ON_ERROR_STOP on
DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM r4_lab.identity_fence) THEN RAISE EXCEPTION 'MUTATION_SEED_NOT_ROLLED_BACK'; END IF;
 IF position('FOR UPDATE' in pg_get_functiondef('r4_lab.lock_identity(text,uuid,uuid,bigint)'::regprocedure))=0 THEN RAISE EXCEPTION 'MUTATION_NOT_ROLLED_BACK'; END IF;
END $$;
SELECT 'NF43_LIMITED_POST_ROLLBACK_READBACK_PASS';
-- Test default privileges of the actual object creator, without persistent changes.
BEGIN;
SET LOCAL ROLE r4_lab_owner;
CREATE FUNCTION r4_lab.future_acl_probe() RETURNS integer LANGUAGE sql AS 'SELECT 1';
RESET ROLE;
SELECT CASE WHEN has_function_privilege('r4_acl_actor','r4_lab.future_acl_probe()','EXECUTE') THEN 'NF52_CURRENT_DEFAULT_PUBLIC_EXPOSURE' ELSE 'NF52_CURRENT_DEFAULT_DENIED' END;
ROLLBACK;
-- Current default exposure is a finding, not a qualification PASS.
