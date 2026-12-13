-- Synthetic minimal schema, not a Django migration execution.
CREATE ROLE lab_reader LOGIN PASSWORD 'synthetic-reader-only' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE TABLE public.django_migrations(app varchar(255),name varchar(255));
INSERT INTO public.django_migrations VALUES ('ai_core','0007_image_job_lease_recovery');
CREATE TABLE public.ai_core_aiimagejob (
 id integer PRIMARY KEY, status varchar(12) NOT NULL,
 worker_id varchar(64) NOT NULL DEFAULT '', fencing_token bigint NOT NULL DEFAULT 0,
 ledger_state varchar(16) NOT NULL DEFAULT 'none', lease_until timestamptz,
 heartbeat_at timestamptz, claimed_at timestamptz, dispatch_intent_at timestamptz,
 CONSTRAINT ai_image_ledger_state_valid CHECK(ledger_state IN ('none','reserving','reserved','finalized','uncertain','released','refused','unacknowledged')),
 CONSTRAINT ai_image_running_has_lease CHECK(status <> 'running' OR fencing_token=0 OR (lease_until IS NOT NULL AND worker_id <> ''))
);
CREATE INDEX ai_image_lease_idx ON public.ai_core_aiimagejob(status,lease_until);
INSERT INTO public.ai_core_aiimagejob(id,status) VALUES (1,'queued'),(2,'running'),(3,'uncertain');
GRANT USAGE ON SCHEMA public TO lab_reader;
GRANT SELECT ON public.django_migrations,public.ai_core_aiimagejob TO lab_reader;
