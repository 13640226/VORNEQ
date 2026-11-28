# PostgreSQL-Versionsabdeckung in CI (PG18-01)

Stand: 2026-11-28 · Basis: `main` @ `436a83331e03c790afbc269ab65c3619317c4cd3`

## Abdeckung

| Job (Check-Name) | PostgreSQL | Python | Status |
|---|---|---|---|
| `test (3.11/3.12/3.14)` | – (SQLite) | 3.11, 3.12, 3.14 | unverändert |
| `test-postgres (3.11/3.12/3.14)` | 16 (Digest-gepinnt) | 3.11, 3.12, 3.14 | unverändert |
| `test-postgres-18 (3.11/3.12/3.14)` | 18.7 (`18.7-bookworm`, Digest-gepinnt) | 3.11, 3.12, 3.14 | neu, Release-Gate nach MAIN-GATE-01 |

Hintergrund: Der Betrieb wurde historisch mit PostgreSQL 18 gemeldet, die CI prüfte bisher nur 16.
Die tatsächliche Live-Version ist in diesem Dokument **nicht** verifiziert.

## Sicherheitsmodell (unverändert übernommen)

- Offizielles Image, unveränderlich per Digest gepinnt; ein falscher Digest lässt den Pull scheitern (fail closed).
- Wheels nur aus `requirements-ci.lock` mit `--require-hashes --only-binary=:all:`.
- Projektcode läuft als uid 1001, `--cap-drop ALL`, `no-new-privileges`, ohne Credentials.
- Netzwerk: `docker network create --internal ci-db`. Der Testcontainer erreicht nur die Wegwerf-Datenbank,
  kein Internet. `--network none` wird hier bewusst nicht verwendet, weil die Datenbank erreichbar sein muss.
- `scripts/ci_offline_tests.sh` prüft Host-Alias `postgres`, Datenbank-/Benutzeridentität und private Job-Netz-Adresse.
- Zusätzlich prüft der Job vor den Tests, dass `server_version_num` numerisch ist und die Hauptversion exakt 18 ergibt (`num / 10000 = 18`).
- Aufräumen mit `if: always()`, auch bei fehlgeschlagenen Tests.
- Keine Produktionsdaten, keine Produktions-Credentials, keine externen KI-Anbieter, keine kostenpflichtigen Anfragen.

## Wirkung auf Gates

| Bereich | Wirkung |
|---|---|
| CI-Workflow-Ergebnis | Ein Fehlschlag von `test-postgres-18` macht den Workflow `CI` rot (sichtbar, nicht verborgen). |
| Deploy-Preflight | MAIN-GATE-01: alle neun CI-Jobs und dependencies aus den offiziellen Main-Workflow-Runs fuer den Ziel-SHA. |
| Merge Authorization | Keine Änderung: Bewertung über Owner-Kommentar und SHA, unabhängig von diesem Job. |
| Security Audit | Keine Änderung (eigener Workflow). |
| Required Status Checks | Laut externer Prüfung ist `main` nicht geschützt und es gibt keine Rulesets; daher derzeit keine Pflicht-Checks. |

## Entscheidung des Owners erforderlich

MAIN-GATE-01 macht PostgreSQL 18 zusammen mit allen bisherigen CI-Jobs zum
verpflichtenden Release-Gate im Code. Live-Branch-Protection bleibt eine
separate Owner-Entscheidung. Siehe MAIN_RELEASE_GATE_AND_PROTECTION_PROPOSAL.md.

Historischer Befund von PG18-01: REQUIRED_MAIN_CHECKS enthielt weder die
PostgreSQL-16-Jobs noch test (3.14).

## Image-Herkunft

| Tag | PG_VERSION | Index-Digest | Status |
|---|---|---|---|
| `18.7-bookworm` | 18.7-1.pgdg12+5 (erstellt 2026-11-24) | `sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35` | verwendet |
| `18-bookworm` (früherer Stand) | 18.6-1.pgdg12+2 (erstellt 2026-10-06) | `sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c` | ersetzt |

Beide Digests wurden am 2026-11-28 mit `docker buildx imagetools inspect` gegen die offizielle Registry geprüft.
Der Wechsel auf 18.7 folgt der historisch gemeldeten Betriebsversion 18.7; die Live-Version selbst ist nicht verifiziert.
Aktualisierungen des Digests erfolgen nur als ausdrückliche, geprüfte Änderung.
