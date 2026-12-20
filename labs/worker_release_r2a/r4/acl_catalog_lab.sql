\set ON_ERROR_STOP on
DO $$
BEGIN
 IF EXISTS (
 SELECT 1 FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
 CROSS JOIN LATERAL pg_catalog.aclexplode(COALESCE(p.proacl,pg_catalog.acldefault('f',p.proowner))) a
 WHERE n.nspname='r4_lab' AND a.grantee=0 AND a.privilege_type='EXECUTE'
 ) THEN RAISE EXCEPTION 'NF-23_PUBLIC_EXECUTE'; END IF;
 IF EXISTS (
 SELECT 1 FROM pg_catalog.pg_roles r WHERE r.rolcanlogin AND NOT r.rolsuper
 AND (pg_catalog.pg_has_role(r.oid,'r4_lab_owner','SET') OR pg_catalog.pg_has_role(r.oid,'r4_lab_owner','USAGE'))
 ) THEN RAISE EXCEPTION 'NF-24_OWNER_MEMBERSHIP'; END IF;
END $$;
SELECT 'NF-23_PASS' AS marker;
SELECT 'NF-24_PASS_NON_SUPERUSER' AS marker;
-- Superuser bootstrap is explicitly trusted in this disposable LAB.
SELECT r.rolname,r.rolsuper,r.rolcanlogin FROM pg_catalog.pg_roles r WHERE r.rolname LIKE 'r4_lab_%' OR r.rolsuper;
SELECT p.oid::regprocedure,p.proacl,p.prosecdef,p.proconfig FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='r4_lab' ORDER BY 1;
