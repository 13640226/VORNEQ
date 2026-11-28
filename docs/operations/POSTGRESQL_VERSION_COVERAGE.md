# PostgreSQL-Versionsabdeckung in CI (PG18-01)

Stand: 2026-11-28 · Basis: `main` @ `436a83331e03c790afbc269ab65c3619317c4cd3`

## Abdeckung

| Job (Check-Name) | PostgreSQL | Python | Status |
|---|---|---|---|
| `test (3.11/3.12/3.14)` | – (SQLite) | 3.11, 3.12, 3.14 | unverändert |
| `test-postgres (3.11/3.12/3.14)` | 16 (Digest-gepinnt) | 3.11, 3.12, 3.14 | unverändert |
| `test-postgres-18 (3.11/3.12/3.14)` | 18 (`18-bookworm`, Digest-gepinnt) | 3.11, 3.12, 3.14 | neu, informativ |

Hintergrund: Der Betrieb wurde historisch mit PostgreSQL 18 gemeldet, die CI prüfte bisher nur 16.
Die tatsächliche Live-Version ist in diesem Dokument **nicht** verifiziert.

## Sicherheitsmodell (unverändert übernommen)

- Offizielles Image, unveränderlich per Digest gepinnt; ein falscher Digest lässt den Pull scheitern (fail closed).
- Wheels nur aus `requirements-ci.lock` mit `--require-hashes --only-binary=:all:`.
- Projektcode läuft als uid 1001, `--cap-drop ALL`, `no-new-privileges`, ohne Credentials.
- Netzwerk: `docker network create --internal ci-db`. Der Testcontainer erreicht nur die Wegwerf-Datenbank,
  kein Internet. `--network none` wird hier bewusst nicht verwendet, weil die Datenbank erreichbar sein muss.
- `scripts/ci_offline_tests.sh` prüft Host-Alias `postgres`, Datenbank-/Benutzeridentität und private Job-Netz-Adresse.
- Zusätzlich prüft der Job vor den Tests, dass der Server tatsächlich Version 18 meldet.
- Aufräumen mit `if: always()`, auch bei fehlgeschlagenen Tests.
- Keine Produktionsdaten, keine Produktions-Credentials, keine externen KI-Anbieter, keine kostenpflichtigen Anfragen.

## Wirkung auf Gates

| Bereich | Wirkung |
|---|---|
| CI-Workflow-Ergebnis | Ein Fehlschlag von `test-postgres-18` macht den Workflow `CI` rot (sichtbar, nicht verborgen). |
| Deploy-Preflight | Keine Änderung: `scripts/deploy_control.py` (`REQUIRED_MAIN_CHECKS`) prüft nur `test (3.11)`, `test (3.12)` und `dependencies` nach Check-Namen. |
| Merge Authorization | Keine Änderung: Bewertung über Owner-Kommentar und SHA, unabhängig von diesem Job. |
| Security Audit | Keine Änderung (eigener Workflow). |
| Required Status Checks | Laut externer Prüfung ist `main` nicht geschützt und es gibt keine Rulesets; daher derzeit keine Pflicht-Checks. |

## Entscheidung des Owners erforderlich

PostgreSQL 18 als verpflichtendes Release-Gate (Aufnahme in `REQUIRED_MAIN_CHECKS` oder in Branch-Protection)
ist **nicht** Teil dieser Änderung und erfordert eine ausdrückliche Owner-Freigabe.

Offener Befund für eine spätere Phase: `REQUIRED_MAIN_CHECKS` enthält weder die PostgreSQL-16-Jobs noch `test (3.14)`.
