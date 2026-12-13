# OPS-09A — Deploy-Watch Code-Audit (nur lesend)

**Repository:** 13640226/VORNEQ
**Geprüfter main-Stand:** `48c7e36fdac4e90dfa96aa344b3f7c2cf78484cc` (Merge PR #805, 2026-12-01T06:23:24Z)
**Live-Stand beider Umgebungen zum Prüfzeitpunkt:** `9f2ab8a14b00fe7138fa5815b10e87cfe75ba655` (main ist weiter)
**Geprüfte Dateien (lokale Kopien unter `raw/code/`):**
- `.github/workflows/deploy-watch.yml`
- `.github/workflows/deploy.yml`
- `scripts/deploy_control.py` (484 Zeilen)
- `scripts/deploy_watch_alert.py` (161 Zeilen)
- `config/health.py` (Funktion `release_identifier`)

Methode: statisches Lesen des Quelltexts. Keine Ausführung, kein Workflow-Start, keine Tests gegen GitHub/Render.

## Kernbefund zur Semantik

Deploy Watch vergleicht **nicht** den Live-Stand mit der Eigentümer-Freigabe in #448, sondern mit der **letzten erfolgreichen GitHub-Deployment-Ressource** der Umgebung (`last_successful_sha`). Eine Drift bedeutet daher: *„Der Live-Stand stammt nicht aus dem letzten erfolgreichen kontrollierten Workflow-Deploy."* Sie bedeutet nicht automatisch *„für diesen SHA gab es keine Freigabe"*. Diese Unterscheidung ist für die historische Klassifikation entscheidend.

## Prüfpunkte

| # | Prüfpunkt | Befund | Bewertung |
|---|---|---|---|
| 1 | Authorization parsing | `decide_deploy`: nur Kommentare von `13640226` mit `type=User` und `author_association=OWNER`; `fullmatch` auf genau eine Zeile `OWNER-AUTH-DEPLOY <ID> <env> @ <40-hex>`; bearbeitete Kommentare (`updated_at != created_at`) werden verworfen; `OWNER-AUTH-DEPLOY-REVOKE <ID>` entfernt eine Freigabe; jede ID nur einmal nutzbar (`authorization_used`). | Robust (fail-closed). Gilt aber nur im Deploy-Workflow; **Watch wertet Freigaben gar nicht aus**. |
| 2 | Environment binding | Freigabe-Regex bindet `staging|production`; Workflow-Job nutzt GitHub-Environment `deploy-<env>`; Hook-URL wird gegen fest eingetragene Render-Service-IDs geprüft (`EXPECTED_SERVICE_IDS`). Watch filtert Deployments nach Umgebungsname `staging`/`production`. | Gut. Die GitHub-Environments haben laut API **keine Required Reviewers**, nur Branch-Policy. |
| 3 | SHA validation | Deploy: voller 40-stelliger Hex-SHA, in `main` enthalten (`compare`), CI grün auf genau diesem SHA. Watch: `release_matches` = Präfixvergleich, Mindestlänge 7. | Deploy-Seite stark. Watch akzeptiert Kurz-SHAs ≥ 7 Zeichen aus `/health/`; bei 7–11 Zeichen theoretisch Kollisionsrisiko (gering). Health liefert derzeit 40 Zeichen. |
| 4 | Timestamp ordering | `last_successful_sha` nimmt die erste Deployment-Ressource (API-Reihenfolge neueste zuerst), deren **neuester** Status `success` ist. Kein Abgleich von Beobachtungs-, Deploy- und Freigabezeit. Nur **eine Seite** (`per_page=100`) wird gelesen. | Lücke: Bei > 100 Deployments einer Umgebung ohne Erfolg in den neuesten 100 → falscher Zustand „no successful controlled deploy". Kein Zeitbezug in der Meldung außer Alarmzeit. |
| 5 | Successful deployment correlation | Watch prüft weder `creator` noch `description` (`authorized by <ID>`) der Deployment-Ressource. Jede Identität mit `deployments: write` kann eine „erfolgreiche" Ressource erzeugen. | **Lücke:** Die Referenz des Watch ist fälschbar bzw. nicht an eine Freigabe gebunden. |
| 6 | Duplicate alert prevention | `deploy_watch_alert.py`: SHA-256-Marker über den Drift-Text; neuer Kommentar nur bei geändertem Zustand gegenüber dem **letzten Bot-Marker**; Marker in Fremdkommentaren werden ignoriert (Spoofing-Schutz); mehrere offene Alarm-Issues → Abbruch. | Gut. Hinweis: Rückkehr zu einem früheren Zustand (A→B→A) erzeugt korrekt einen neuen Kommentar; ein dauerhafter Zustand wird nur einmal geschrieben. |
| 7 | Stale observation handling | `concurrency: cancel-in-progress`; stündlicher Cron `13 * * * *` plus `workflow_run` nach „Deploy". Kein Vermerk, wie alt die Beobachtung relativ zum Deploy ist; kein Retry bei Health-Fehler. | Teilweise. Ein laufender, noch nicht abgeschlossener Workflow-Deploy wird zwischen Hook und Status `success` als Drift gemeldet (kurzes Fenster). |
| 8 | Missing authorization handling | Watch: keine erfolgreiche Ressource → Drift `no successful controlled deploy recorded`. Deploy: fehlende/bearbeitete/widerrufene/verbrauchte Freigabe → `DENY`. | Fail-closed. |
| 9 | Unknown release handling | `/health/` nicht 200, Timeout, ungültiges JSON oder kein Hex-Wert → `release` = `unknown` → Drift `live release is unknown`. | Fail-closed (so in #544 Kommentare 46/47 beobachtet). |
| 10 | Fail-closed behavior | Deploy: alle Vorbedingungen vor dem Hook, Wiederholung unmittelbar vor dem Hook (TOCTOU-Schutz). Watch: Ausnahme in GitHub-API-Aufrufen → Exit 1 → **Alarmschritt läuft nicht** (nur bei `drift == 'true'`). Alarm-Helper: Fehler → Exit 1 ohne Issue-Eintrag. | Deploy fail-closed. Watch scheitert **still** (fehlgeschlagener Lauf, aber kein Eintrag in #544, keine Benachrichtigung). |

## Weitere sicherheitsrelevante Beobachtungen

1. **Release-Identität ist nicht attestiert.** `config/health.py` gibt `VORNEQ_RELEASE` Vorrang vor `RENDER_GIT_COMMIT`. Ein gesetzter, nicht aktualisierter `VORNEQ_RELEASE` würde einen falschen Stand melden (Drift verdeckt oder vorgetäuscht). Ob die Variable in Render gesetzt ist, ist ohne Render-Zugriff **nicht geprüft**.
2. **Strukturelle Dauer-Drift.** `preflight` verweigert einen Workflow-Deploy, wenn der SHA bereits live ist (`sha is already live`). Wurde ein freigegebener SHA zuerst außerhalb des Workflows (Dashboard/API/Hook) live geschaltet, kann der kontrollierte Deploy desselben SHA **nicht mehr nachgeholt werden**. Die Drift bleibt bis zum nächsten neuen SHA bestehen, obwohl eine Freigabe existiert.
3. **Keine technische Sperre gegen Deploys außerhalb des Workflows.** Render-Dashboard, Render-API und Deploy Hook bleiben unabhängig nutzbar; Watch kann sie nur nachträglich erkennen (bereits in #448, OWNER-DEC-G4-OPEN-01, als offen festgehalten).
4. **Watch-Workflow läuft aus `main`.** Eine Änderung an `deploy_control.py`/`deploy-watch.yml` auf `main` ändert die Kontrolle selbst; Schutz hängt am Ruleset `VORNEQ-MAIN-PROTECTION-V1` (aktiv seit 2026-11-28) und dem Merge-Authorization-Workflow.
5. **Alarm-Issue-Titel ist das einzige Auffindungsmerkmal.** Ein zweites offenes Issue mit identischem Titel lässt jeden weiteren Alarm scheitern (bewusst fail-closed, aber ein Denial-of-Alert durch jede Person mit Issue-Schreibrecht).

## Gesamtbewertung

```text
DEPLOY_PATH_CONTROLS (deploy.yml + preflight)  = STRONG, FAIL_CLOSED
DEPLOY_WATCH_DETECTION                         = FUNCTIONAL, DETECTS PATH DEVIATION
DEPLOY_WATCH_REFERENCE_INTEGRITY               = WEAK (unbound to authorization/creator)
DEPLOY_WATCH_ERROR_SIGNALLING                  = WEAK (silent failure on API errors)
TECHNICAL_PREVENTION_OF_OUT_OF_PATH_DEPLOYS    = NONE (detection only)
RELEASE_IDENTITY_ATTESTATION                   = NONE (env-var based)
```
