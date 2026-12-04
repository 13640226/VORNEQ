# VORNEQ — OPS-09A: Historische Deployment-Drift & Ursachenanalyse

**Datum:** 2026-12-04 · **Repository:** 13640226/VORNEQ · **Modus:** STRICT_READ_ONLY (GitHub-API GET + lokale Evidenz)
**Geprüfter main:** `48c7e36fdac4e90dfa96aa344b3f7c2cf78484cc` · **Live (beide Umgebungen):** `9f2ab8a14b00fe7138fa5815b10e87cfe75ba655`
**Ausführungsort:** LAPTOP-SUQL6ATI, Python 3.12 + `gh` 2.100.0; alle Skripte unter `tools/`, Rohdaten unter `raw/`, Zwischenstände unter `analysis/`.

## 1. Evidenzprüfung (Schritt 1)

- Paket `issue544-utf8-fix-20261204`: alle 7 Dateien vorhanden, `corrected_body.txt` = `readback_body.txt` = `1f4dfe7dbc1b8ec13156cfd4fe31041df6cf04714670adfdb785f31bbd0dab1a` ✔
- Kommentar 7397596623 erneut von GitHub gelesen (`raw/comment_7397596623_recheck.json`): `updated_at` 2026-12-04T01:16:45Z, Inhalt identisch mit `corrected_body.txt`, 0 Ersatzzeichen ✔

## 2. Datengrundlage

| Quelle | Umfang |
|---|---|
| #544 Issue-Text + Kommentare | 1 + 50 (48 Bot-Drift-Meldungen, 1 OWNER-AUTH-MERGE, 1 Nachweis-Kommentar) |
| #448 Kommentare | 247 (242 Eigentümer, 5 Kollege); 120 OWNER-AUTH-DEPLOY-Zeilen, 5 Widerrufe |
| GitHub-Deployments | 434 Ressourcen inkl. aller Statusverläufe |
| Workflow-Läufe | 1000 (API-Grenze; Fenster 2026-11-24 bis 2026-12-04) |
| Code | deploy-watch.yml, deploy.yml, deploy_control.py, deploy_watch_alert.py, config/health.py, alle 25 Workflows |

**Nicht genutzt (nicht freigegeben):** Render-API/Dashboard. Render-Angaben stammen ausschließlich aus früheren, in #448 dokumentierten Lesevorgängen und sind entsprechend gekennzeichnet.

## 3. Zentrale Erkenntnis zur Bedeutung einer Drift

Deploy Watch vergleicht den Live-Stand mit der **letzten erfolgreichen GitHub-Deployment-Ressource**, nicht mit den Freigaben in #448. Eine Drift heißt also: *der Live-SHA wurde nicht über `deploy.yml` live geschaltet*. Ob für den SHA eine Freigabe existierte, wurde in OPS-09A separat korreliert.

## 4. Historische Zeitleiste (Kurzfassung, Details in HISTORICAL_DRIFT_TIMELINE.json)

- **49 Alarm-Einträge** (2026-11-06 bis 2026-11-28) mit **79 Umgebungs-Zeilen**, **62 unterscheidbare Episoden** (Umgebung + Live-SHA): 33 Production, 29 Staging.
- Alle aufgelösten Live-SHAs liegen in der `main`-Historie; Abstand Commit → erste Beobachtung: Median 1,7 h (0,1–22,8 h). Das Muster entspricht dem Live-Schalten frisch gemergter main-Commits außerhalb des Workflows.
- In 11 von 30 Doppelmeldungen lief **derselbe SHA in beiden Umgebungen** gleichzeitig.

| Klassifikation | Zeilen | Episoden |
|---|---:|---:|
| VERIFIED_UNAUTHORIZED_DEPLOY — ohne jede passende Freigabe | 69 | 54 |
| VERIFIED_UNAUTHORIZED_DEPLOY — Freigabe vorhanden, aber außerhalb des Workflows live | 7 | 5 |
| AUTHORIZATION_TIMING_MISMATCH (Freigabe 77 s nach Beobachtung) | 1 | 1 |
| RELEASE_IDENTITY_UNKNOWN (`/health/` ohne release) | 2 | 2 |
| MONITORING_FALSE_POSITIVE | 0 | 0 |
| **Summe** | **79** | **62** |

„VERIFIED" bedeutet: Live-Stand per Health belegt **und** keine kontrollierte erfolgreiche Ressource vorhanden. Es bedeutet **nicht**, dass Auslöser oder Akteur verifiziert sind.

## 5. Ursachenanalyse (Details: ROOT_CAUSE_MATRIX.csv)

**Unmittelbarer Mechanismus (belegt für alle 59 VERIFIED-Episoden):** Live-Schaltung außerhalb von `deploy.yml`, ermöglicht durch das Fehlen einer technischen Sperre (H15).

**Belegter Auslöser (4 Episoden, dokumentarisch aus #448, in OPS-09A nicht erneut bei Render gelesen):**
- Production `1c0f38b87130` und `1e2606de3d9a`: `trigger=manual` (Tabelle V1.3, 24/24 manuell; Eigentümer-Erklärung 2026-11-07)
- Production `500b2c094770`: `trigger=manual`, `dep-dbq71vijnfac73ev2qrg` (Freigabe PROD-05 existierte, Ausführung aber manuell)
- Staging `3f723533623d`: `trigger=api`, `dep-dbqio0uc6qcc73ffbrcg`

**Ungeklärt (58 Episoden):** Trigger und Akteur sind in GitHub nicht dokumentiert. Eine Render-Deploy-Historie ist dafür erforderlich.

**Geprüft und nicht gestützt:** falsche SHA-Wahl, Auto-Deploy (laut Dokumentation aus), Kurz/Voll-SHA-Fehler, Race Condition, Vermischung der Umgebungen, Fehlerkennung der Version, Zeitversatz Deploy/Watch (0 Falsch-Positive). `service_updated` (Production `ce54f993`) wurde geprüft und zeitlich **ausgeschlossen**: der Redeploy endete erst nach der Beobachtung.

## 6. Autorisierungs-Korrelation (AUTHORIZATION_CORRELATION.json)

- 118 formal gültige Freigaben: **106** mit erfolgreichem kontrollierten Deploy, 2 mit fehlgeschlagenem, **10 ohne** kontrollierten Deploy.
- 6 freigegebene SHAs (7 Freigabezeilen, PR578-PRODUCTION-01 doppelt gepostet) tauchten als Drift auf: PROD-05, PR578-PRODUCTION-01, C02-STAGING-20261116-01, C02-STAGING-PR632-20261116-01, FIX-692-STAGING-01 (Freigabe vor der Beobachtung, Ausführung nicht über den Workflow) sowie VOICE-STAGING-20261122-01 (Freigabe erst nach der Beobachtung). Für keinen dieser SHAs existiert eine kontrollierte Deployment-Ressource.
- 4 Ressourcen in `staging`/`production` ohne Freigabe-Marker, erzeugt durch Job-Environments anderer Workflows → Mechanismus G3.

## 7. Deploy-Watch-Audit (DEPLOY_WATCH_CODE_AUDIT.md)

Deploy-Pfad stark und fail-closed. Watch erkennt Pfadabweichungen korrekt (0 Falsch-Positive), hat aber Schwächen: Referenz nicht an Freigabe gebunden (G2), Namenskollision der Environments (G3), stilles Scheitern bei API-Fehlern (G4), reale Laufdichte nur 2–3×/Tag (G5), nicht attestierte Release-Identität (G6), keine Nachholmöglichkeit (G7).

## 8. Aktueller Stand

2026-12-04T01:07:14Z: Staging und Production `health=ok`, voller SHA `9f2ab8a14b00fe7138fa5815b10e87cfe75ba655` = SEC03-Freigaben (#448 Kommentare 7246493482, 7246609229, Autor 13640226). Letzter Watch-Lauf 2026-12-03T18:08:33Z `success`, kein neuer Alarm seit 2026-11-28.

## 9. Einschränkungen

- Keine Render-Daten in OPS-09A; Render-Angaben nur dokumentarisch aus #448.
- Workflow-Läufe vor 2026-11-24 nicht im Abruf (API-Grenze); Watch-Läufe pro Drift sind über die Run-URL im Alarm referenziert.
- Health-Rohantworten wurden historisch nicht archiviert; nur der vom Watch gemeldete Präfix ist belegt.
- Analyse durch einen KI-Assistenten auf Anweisung des Eigentümers; keine unabhängige menschliche Prüfung.
- Während der Erhebung traten auf dem Laptop zeitweise Netzwerkfehler auf; betroffene Abfragen wurden mit Wiederholung erneut ausgeführt und das Ergebnis in `analysis/check2.json` festgehalten.

## 10. Abschlussbericht

```text
HISTORICAL_DRIFTS_TOTAL              = 79 environment drift rows in 49 alerts / 62 distinct episodes
DRIFTS_WITH_VERIFIED_ROOT_CAUSE      = 4 rows / 4 episodes (documentary Render trigger: manual x3, api x1)
DRIFTS_WITHOUT_VERIFIED_ROOT_CAUSE   = 75 rows / 58 episodes
UNAUTHORIZED_DEPLOYMENTS_VERIFIED    = 59 episodes outside deploy.yml (54 without any matching owner authorization, 5 authorized SHA but not via workflow)
FALSE_POSITIVES_VERIFIED             = 0
AUTHORIZATION_TIMING_MISMATCHES      = 1
DEPLOY_WATCH_RELIABILITY             = FUNCTIONAL_WITH_GAPS (no false positives; unbound reference, env-name collision, silent failure, 2-3 runs/day)
TECHNICAL_DEPLOY_PREVENTION          = NONE (detection only)
CURRENT_DRIFT_STATUS                 = OBSERVED_CLEAR (2026-12-04T01:07:14Z, full SHA verified)
ISSUE_544_CLOSURE_ELIGIBILITY        = NOT_ELIGIBLE
SECURITY_BLOCKERS                    = G11 historical trigger/actor unresolved (58 episodes); G1 no technical prevention; G2/G3 watch reference integrity; no owner closure authorization
NEXT_RECOMMENDED_STEP                = OPS-09B read-only Render deploy-history audit (separate owner authorization required)
LIVE_RELEASE_HOLD                    = PRESERVED
FINAL_VERDICT                        = READ_ONLY_INVESTIGATION_COMPLETE / ROOT_CAUSE_PARTIALLY_VERIFIED / CLOSURE_BLOCKED
```

Keine Commits, Pushes, Merges, Deploys, Migrationen, Render-, Secret- oder Ruleset-Änderungen; keine Issue-Schließung, keine Kommentaränderung. #544 und #448 bleiben offen.
