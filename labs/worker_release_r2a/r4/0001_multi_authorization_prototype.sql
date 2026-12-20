-- Structural prototype only; not a qualified authority or production migration.
-- Run only on a fresh disposable PostgreSQL 18.7 instance.
BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::integer <> 180007
 OR current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes'
 THEN RAISE EXCEPTION 'R4_DISPOSABLE_ONLY'; END IF;
END $$;
CREATE SCHEMA r4_lab;
REVOKE ALL ON SCHEMA r4_lab FROM PUBLIC;
CREATE TABLE r4_lab.barrier (
 epoch uuid NOT NULL, service text NOT NULL, environment text NOT NULL CHECK(environment='lab'),
 generation bigint NOT NULL DEFAULT 0 CHECK(generation>=0),
 state text NOT NULL DEFAULT 'FREE' CHECK(state IN ('FREE','HELD','RECONCILIATION_REQUIRED','RELEASED')),
 operation_id uuid,
 PRIMARY KEY(epoch,service,environment),
 CHECK ((state='FREE' AND generation=0 AND operation_id IS NULL)
 OR (state<>'FREE' AND generation>0 AND operation_id IS NOT NULL))
);
CREATE TABLE r4_lab.authorization (
 auth_id text PRIMARY KEY, comment_id bigint NOT NULL UNIQUE CHECK(comment_id>0),
 operation_id uuid NOT NULL UNIQUE, epoch uuid NOT NULL, service text NOT NULL,
 environment text NOT NULL CHECK(environment='lab'), candidate text NOT NULL CHECK(candidate ~ '^[0-9a-f]{40}$'),
 evidence_digest text NOT NULL CHECK(evidence_digest ~ '^[0-9a-f]{64}$'),
 witness_digest text NOT NULL CHECK(witness_digest ~ '^[0-9a-f]{64}$'),
 attempt_xid xid8 NOT NULL UNIQUE, database_identity text NOT NULL,
 issued_at timestamptz NOT NULL, expires_at timestamptz NOT NULL CHECK(expires_at>issued_at),
 FOREIGN KEY(epoch,service,environment) REFERENCES r4_lab.barrier,
 UNIQUE(auth_id,operation_id,epoch,service,environment)
);
CREATE TABLE r4_lab.consumption (
 auth_id text PRIMARY KEY, operation_id uuid NOT NULL UNIQUE, epoch uuid NOT NULL,
 service text NOT NULL, environment text NOT NULL, generation bigint NOT NULL CHECK(generation>0),
 FOREIGN KEY(auth_id,operation_id,epoch,service,environment)
 REFERENCES r4_lab.authorization(auth_id,operation_id,epoch,service,environment),
 UNIQUE(epoch,service,environment,generation)
);
CREATE TABLE r4_lab.receipt (
 sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 operation_id uuid NOT NULL REFERENCES r4_lab.consumption(operation_id),
 event_type text NOT NULL CHECK(event_type IN ('ADMITTED','RECONCILIATION_REQUIRED','RELEASED')),
 canonical_version integer NOT NULL CHECK(canonical_version=1),
 previous_hash text NOT NULL CHECK(previous_hash ~ '^[0-9a-f]{64}$'),
 receipt_hash text NOT NULL UNIQUE CHECK(receipt_hash ~ '^[0-9a-f]{64}$'),
 body jsonb NOT NULL
);
REVOKE ALL ON ALL TABLES IN SCHEMA r4_lab FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA r4_lab FROM PUBLIC;
-- No runtime grants or admission/release functions until authenticated contract,
-- serialized canonical hashing and ACL tests are implemented.
COMMIT;
