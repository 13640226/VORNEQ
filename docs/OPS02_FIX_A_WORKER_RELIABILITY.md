# OPS-02 FIX-A — image worker process reliability

Scope: polling-command reliability only. No live configuration change, schema
migration, provider call, or automatic requeue/reconciliation of a claimed job.

The observed Render start command ends in `|| sleep infinity`. It masks the
nonzero exit of the Python worker. An allocated Render instance is not proof
that the queue consumer is alive.

Proposed start command (owner approval required separately; do not apply now):

```sh
exec env DJANGO_SETTINGS_MODULE=config.settings_render python manage.py run_image_jobs --loop --poll-seconds 5 --max-consecutive-db-errors 3 --max-backoff-seconds 60
```

The loop checks the existing gates before each iteration, clears old DB
connections, and handles only Django OperationalError and InterfaceError as
bounded transient failures. It discards connections and polls the queue again,
not the same claimed job. A successful poll resets the consecutive error
counter. Persistent DB errors, unexpected errors, failed connection cleanup,
and closed gates terminate with a nonzero exit. One-shot mode never retries.

Fixed diagnostic codes: IMAGE_WORKER_DB_RETRY, IMAGE_WORKER_DB_RECOVERED,
IMAGE_WORKER_DB_FAILURE_LIMIT, IMAGE_WORKER_DB_CLOSE_FAILED,
IMAGE_WORKER_UNEXPECTED_FAILURE. No database exception text is emitted.

Run focused tests using the repository's isolated CI configuration:

```sh
python manage.py test apps.ai_core.tests.test_ops02_worker_reliability
```

The tests mock queue and connection calls and use no real provider. Existing
queue semantics (only QUEUED claims; RUNNING and UNCERTAIN are not retried)
are unchanged. Crash recovery and stale RUNNING jobs remain FIX-B scope.
A supervisor can only observe exits once the masking fallback is removed.
Do not declare live Worker health or authorize deployment from FIX-A alone.
