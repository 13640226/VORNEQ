#!/usr/bin/env bash
# Disposable GitHub-only, no published ports, no external DB/credentials.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_OS:-}" = Linux
test "${GITHUB_REPOSITORY:-}" = 13640226/VORNEQ
test "${GITHUB_REF_NAME:-}" = test/worker-recovery-03db-r2-pg18-20261213
PG_IMAGE=postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35
export PG_IMAGE
lab=$(mktemp -d)
export LAB_DIR="$lab"
cleanup() {
  docker rm -f worker-r2-pg >/dev/null 2>&1 || true
  docker network rm worker-r2-net >/dev/null 2>&1 || true
  rm -rf -- "$lab"
}
trap cleanup EXIT
mkdir -p evidence
docker pull "$PG_IMAGE"
docker network create --internal worker-r2-net >/dev/null
test "$(docker network inspect -f '{{.Internal}}' worker-r2-net)" = true
# Fresh short-lived lab CA and server certificate. No live private key.
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=worker-r2-lab-ca \
 -keyout "$lab/ca.key" -out "$lab/ca.crt" >/dev/null 2>&1
openssl req -new -newkey rsa:2048 -nodes -subj /CN=lab-pg \
 -keyout "$lab/server.key" -out "$lab/server.csr" >/dev/null 2>&1
printf 'subjectAltName=DNS:lab-pg\nextendedKeyUsage=serverAuth\n' > "$lab/ext.cnf"
openssl x509 -req -in "$lab/server.csr" -CA "$lab/ca.crt" -CAkey "$lab/ca.key" \
 -CAcreateserial -days 1 -extfile "$lab/ext.cnf" -out "$lab/server.crt" >/dev/null 2>&1
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=worker-r2-wrong-ca \
 -keyout "$lab/wrong.key" -out "$lab/wrong.crt" >/dev/null 2>&1
chmod 644 "$lab/"*.crt
docker run -d --name worker-r2-pg --network worker-r2-net --network-alias lab-pg \
 --network-alias wrong-host --memory 512m \
 -e POSTGRES_USER=lab_admin -e POSTGRES_PASSWORD=synthetic-admin-only \
 -e POSTGRES_DB=lab_app "$PG_IMAGE" \
 -c fsync=on -c synchronous_commit=on -c full_page_writes=on >/dev/null
for i in $(seq 1 60); do
  if docker exec worker-r2-pg pg_isready -U lab_admin -d lab_app >/dev/null 2>&1; then break; fi
  sleep 1
done
# Wait for final server, not transient init process.
for i in $(seq 1 30); do
  if docker exec worker-r2-pg psql -U lab_admin -d lab_app -tAc "SELECT current_setting('server_version_num')" 2>/dev/null | grep -qx 180007; then break; fi
  sleep 1
done
test "$(docker exec worker-r2-pg psql -U lab_admin -d lab_app -tAc 'SHOW server_version_num')" = 180007
docker cp "$lab/server.crt" worker-r2-pg:/tmp/r2-server.crt
docker cp "$lab/server.key" worker-r2-pg:/tmp/r2-server.key
docker exec -u 0 worker-r2-pg sh -ec 'chown postgres:postgres /tmp/r2-server.key /tmp/r2-server.crt; chmod 600 /tmp/r2-server.key; chmod 644 /tmp/r2-server.crt'
docker exec worker-r2-pg psql -X -v ON_ERROR_STOP=1 -U lab_admin -d lab_app \
 -c "ALTER SYSTEM SET ssl_cert_file = '/tmp/r2-server.crt'" \
 -c "ALTER SYSTEM SET ssl_key_file = '/tmp/r2-server.key'" \
 -c "ALTER SYSTEM SET ssl = on" -c "SELECT pg_reload_conf()" >/dev/null
for i in $(seq 1 20); do
  if test "$(docker exec worker-r2-pg psql -U lab_admin -d lab_app -tAc 'SHOW ssl')" = on; then break; fi
  sleep 1
done
test "$(docker exec worker-r2-pg psql -U lab_admin -d lab_app -tAc 'SHOW ssl')" = on
docker exec -i worker-r2-pg psql -X -v ON_ERROR_STOP=1 -U lab_admin -d lab_app < qualification/worker_03db_r2/fixture.sql >/dev/null
docker exec worker-r2-pg psql -X -v ON_ERROR_STOP=1 -U lab_admin -d postgres -c 'CREATE DATABASE lab_ledger' >/dev/null
docker exec -i worker-r2-pg psql -X -v ON_ERROR_STOP=1 -U lab_admin -d lab_ledger < qualification/worker_03db_r2/ledger.sql >/dev/null
python3 -m unittest -v config.tests.test_worker_03db_r1_readonly > evidence/r1-tests.log 2>&1 || { cat evidence/r1-tests.log; exit 1; }
python3 -m qualification.worker_03db_r2.native_lab > evidence/r2-tests.log 2>&1 || { cat evidence/r2-tests.log; exit 1; }
cat evidence/r1-tests.log evidence/r2-tests.log
printf '%s\n' "SCOPE=DISPOSABLE_PG18.7_ONLY" "LIVE_SQL=NOT_RUN" "LIVE_RELEASE_HOLD=PRESERVED" > evidence/scope.txt
# Archive contains every file named in the manifest, not just the logs.
mkdir -p evidence/source
cp scripts/worker_03db_r1_readonly.py config/tests/test_worker_03db_r1_readonly.py qualification/worker_03db_r2/{fixture.sql,ledger.sql,native_lab.py,run.sh} evidence/source/
(cd evidence && sha256sum r1-tests.log r2-tests.log scope.txt source/* > SHA256SUMS && sha256sum -c SHA256SUMS)
