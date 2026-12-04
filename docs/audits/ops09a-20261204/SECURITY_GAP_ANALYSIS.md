# OPS-09A — Sicherheitslücken-Analyse Deploy-Kontrolle

**Stand:** 2026-12-04 · main `48c7e36fdac4…` · nur lesend
**Grundlage:** HISTORICAL_DRIFT_TIMELINE.json, AUTHORIZATION_CORRELATION.json, DEPLOY_WATCH_CODE_AUDIT.md, GitHub-API (Environments, Rulesets, Workflow-Läufe)

Bewertung: **Belegt** = durch Code oder API-Daten direkt nachgewiesen. **Risiko** = möglich, aber im untersuchten Zeitraum nicht als eingetreten beobachtet.

| ID | Lücke | Status | Schwere | Evidenz |
|---|---|---|---|---|
| G1 | **Keine technische Sperre** gegen Deploys außerhalb von `deploy.yml` (Render-Dashboard, Render-API, Deploy Hook, Service-Update). | Belegt | Hoch | 59 Episoden mit Live-SHA ohne erfolgreichen kontrollierten Deploy; dokumentierte Trigger `manual`, `api` (zusätzlich `service_updated` als Redeploy-Pfad); OWNER-DEC-G4-OPEN-01 |
| G2 | **Watch-Referenz nicht an Freigabe gebunden**: `last_successful_sha` prüft weder `creator` noch `description = authorized by <ID>`. | Belegt (Code) | Mittel | `deploy_control.py` `last_successful_sha`; 4 Ressourcen in `staging`/`production` ohne Freigabe-Marker |
| G3 | **Environment-Namenskollision**: 13 weitere Workflows nutzen die GitHub-Environments `staging`/`production`; GitHub legt dafür automatisch Deployment-Ressourcen in genau diesen Umgebungen an. Ein erfolgreicher Lauf z. B. von `seed-staging.yml` auf SHA X kann X für den Watch als „autorisiert" erscheinen lassen (Drift verdeckt). | Belegt (Mechanismus), Risiko (Auswirkung) | Mittel | `raw/code/workflows/*`; Ressource 6299769580 (staging, success, 2026-09-07, ohne Marker); 3 `production`-Ressourcen 2026-11-05 mit `error` ohne Marker. Im Drift-Zeitraum keine Verdeckung beobachtet |
| G4 | **Stilles Scheitern des Watch**: API-Fehler → Lauf schlägt fehl, Alarmschritt läuft nicht, kein Eintrag in #544. | Belegt (Code) | Mittel | `deploy-watch.yml` (`if: drift == 'true'`), `main()` Exit 1. Im Fenster 2026-11-24..12-04 alle 72 Watch-Läufe `success` |
| G5 | **Erkennungslatenz**: Cron `13 * * * *` feuert real nur 2–3× täglich. | Belegt | Mittel | 22 `schedule`-Läufe in 10 Tagen; Lücken bis ~22 h (z. B. 2026-12-02T16:05Z → 2026-12-03T18:08Z) |
| G6 | **Release-Identität nicht attestiert**: `/health/` liefert eine Umgebungsvariable; `VORNEQ_RELEASE` überschreibt `RENDER_GIT_COMMIT`. | Belegt (Code), Risiko | Mittel | `config/health.py` `release_identifier()`; ob `VORNEQ_RELEASE` gesetzt ist, nicht geprüft (Render) |
| G7 | **Keine Nachholmöglichkeit**: Ein freigegebener, aber außerhalb des Workflows live geschalteter SHA kann wegen „already live" nicht kontrolliert nachdeployt werden → Dauer-Drift. | Belegt (Code) | Niedrig–Mittel | `preflight` Prüfung 7; 5 Episoden „AUTHORIZED_SHA_OUTSIDE_CONTROLLED_PATH" |
| G8 | **GitHub-Environments ohne Required Reviewers** (`deploy-staging`, `deploy-production`): nur Branch-Policy. Schutz liegt allein im Owner-Actor-Check des Skripts. | Belegt | Niedrig (Ein-Personen-Projekt) | Environments-API |
| G9 | **Alarm-Denial durch doppelten Titel**: Ein zweites offenes Issue mit dem Alarm-Titel blockiert jede weitere Alarmierung (fail-closed, aber still). | Belegt (Code) | Niedrig | `find_open_alert()` |
| G10 | **Weitere Render-Deploy-Fläche**: Render-GitHub-Integration für Service `srv-dadm6fv40ujc73c2dik0` („saman-kherad-staging") mit 212 Deployment-Ressourcen (2026-09-05 bis 2026-11-02). Ob dieser Service noch existiert/Traffic erhält, ist offen. | Belegt (Existenz der Ressourcen), Status offen | Niedrig–Mittel | `raw/deployments.json` Environment `main - saman-kherad-staging`, `performed_via_github_app=render` |
| G11 | **Nachweislücke Akteur/Trigger**: Für 58 von 62 Episoden ist der Render-Trigger und der Auslöser in GitHub nicht dokumentiert; Render-Audit-Logs laut #448 im Plan nicht verfügbar. | Belegt | Hoch (für Abschluss #544) | Timeline `deployment_trigger = UNKNOWN` |

## Was ausdrücklich **nicht** festgestellt wurde

- Kein Live-SHA außerhalb der `main`-Historie (alle aufgelösten Live- und Referenz-SHAs: `compare=ahead`, 0 nicht auflösbar).
- Keine Falsch-Positive des Watch (0 Fälle mit vorheriger erfolgreicher kontrollierter Ressource).
- Kein Nachweis böswilliger Handlung oder Kompromittierung. Die dokumentierten Fälle sind teils vom Eigentümer als bewusst manuell erklärt (2026-11-07).
- Keine aktuelle Drift (2026-12-04T01:07:14Z: beide Umgebungen `9f2ab8a14b00…`, durch SEC03-Freigaben gedeckt).

## Blocker für die Schließung von #544

1. G11 — historische Trigger/Akteure für 58 Episoden ungeklärt (benötigt Render-Audit mit eigener Freigabe).
2. G1 — ohne technische Sperre ist eine Wiederholung nicht ausgeschlossen.
3. G2/G3 — Integrität der Watch-Referenz nicht gesichert.
4. Eigenständige Schließungsfreigabe des Eigentümers liegt nicht vor.
