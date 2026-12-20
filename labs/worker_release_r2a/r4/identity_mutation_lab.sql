\set ON_ERROR_STOP on
BEGIN;
SET LOCAL vorneq.r4_disposable = 'yes';
INSERT INTO r4_lab.identity_fence(singleton,database_identity,epoch,incarnation,checkpoint)
VALUES(true,r4_lab.database_identity(),'11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222',1);
DO $$
DECLARE d text := r4_lab.database_identity();
BEGIN
 PERFORM r4_lab.lock_identity(d,'11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222',1);
 BEGIN
 PERFORM r4_lab.lock_identity(d,'11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222',2);
 RAISE EXCEPTION 'UNEXPECTED_IDENTITY_ACCEPTANCE';
 EXCEPTION WHEN raise_exception THEN
 IF SQLERRM <> 'R4_IDENTITY_HOLD' THEN RAISE; END IF;
 END;
END $$;
SELECT 'NF43_LIMITED_IDENTITY_MISMATCH_PASS';
-- Mutate only within a rolled-back disposable transaction.
CREATE OR REPLACE FUNCTION r4_lab.lock_identity(p_database text,p_epoch uuid,p_incarnation uuid,p_checkpoint bigint)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$ BEGIN RETURN; END $$;
DO $$
BEGIN
 PERFORM r4_lab.lock_identity(r4_lab.database_identity(),'11111111-1111-4111-8111-111111111111','22222222-2222-4222-8222-222222222222',2);
 -- The same mismatch is now accepted: the negative assertion would fail.
 RAISE NOTICE 'NF43_LIMITED_MUTANT_ACCEPTS_STALE_CHECKPOINT';
END $$;
ROLLBACK;
SELECT 'NF43_LIMITED_MUTATION_ROLLBACK_PASS';
