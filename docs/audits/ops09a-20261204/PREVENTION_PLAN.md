# OPS-09A — Präventionsplan (Vorschlag, nicht umgesetzt)

**Status:** Empfehlung. Dieses Dokument ist **keine Freigabe**. Jede Maßnahme braucht eine eigene Eigentümer-Freigabe, einen eigenen PR bzw. eine eigene Render-Änderung und ist in OPS-09A ausdrücklich **nicht** ausgeführt worden.

Bezug: SECURITY_GAP_ANALYSIS.md (G1–G11), ROOT_CAUSE_MATRIX.csv (H01–H18).

## Phase 0 — Nachweis vervollständigen (nur lesend, benötigt eigene Freigabe)

| Nr. | Maßnahme | Schließt | Art |
|---|---|---|---|
| P0.1 | **OPS-09B: Render-Deploy-Historie lesen** für Staging `srv-dbm7dvc9v7es7393g70g` und Production `srv-dadn07eq1p3s73eccau0`, Zeitraum 2026-11-05 bis heute: Deploy-ID, Commit, `trigger`, Start/Ende. Abgleich mit `HISTORICAL_DRIFT_TIMELINE.json` (58 ungeklärte Episoden). | G11 | Render, nur lesend |
| P0.2 | Render-Service-Einstellungen lesen: `autoDeploy`, Branch, gesetzte Variable `VORNEQ_RELEASE` (nur Existenz, kein Wert), API-Keys/verbundene Apps. | H05, G6 | Render, nur lesend |
| P0.3 | Status des Services `srv-dadm6fv40ujc73c2dik0` („saman-kherad-staging") und seiner GitHub-Integration klären. | G10 | Render, nur lesend |

## Phase 1 — Erkennung härten (Code, eigener PR)

| Nr. | Maßnahme | Schließt |
|---|---|---|
| P1.1 | Watch-Referenz nur aus Deployment-Ressourcen mit `description` = `authorized by <ID>`, erzeugt von `github-actions[bot]`, und zusätzlich gegen eine gültige, nicht widerrufene OWNER-AUTH-DEPLOY in #448 prüfen. | G2 |
| P1.2 | Eigene Deployment-Umgebungsnamen für kontrollierte Deploys (z. B. `g4-staging`/`g4-production`) statt `staging`/`production`, damit Job-Environments anderer Workflows keine Referenz erzeugen. | G3 |
| P1.3 | Watch-Fehler sichtbar machen: bei Exit ≠ 0 eigener Alarm-Kommentar „WATCH_ERROR" oder separates Issue; Alarmschritt mit `if: always()` und Fehlerzustand. | G4 |
| P1.4 | Erkennungslatenz senken: zusätzlich externer Zeitgeber (z. B. Render-Cron oder lokaler geplanter Lauf des Drift-Checks) statt nur GitHub-`schedule`; Zielintervall ≤ 1 h. | G5 |
| P1.5 | Drift-Meldung um Beobachtungszeit, vollen SHA und Zeitpunkt der Referenz ergänzen; Health-Rohantwort (ohne Geheimnisse) als Artefakt des Laufs speichern. | H14, Nachweis |
| P1.6 | `release_identifier()`: `RENDER_GIT_COMMIT` bevorzugen; `VORNEQ_RELEASE` nur noch, wenn identisch, sonst `mismatch` melden. | G6 |
| P1.7 | Pagination in `last_successful_sha`, damit > 100 Ressourcen korrekt behandelt werden. | Audit Pkt. 4 |

## Phase 2 — Verhindern statt nur erkennen (Render + Prozess, eigene Freigaben)

| Nr. | Maßnahme | Schließt |
|---|---|---|
| P2.1 | Render-Konto: alle API-Keys und verbundenen Anwendungen prüfen und nicht benötigte entfernen; Deploy Hooks rotieren, nur in `deploy-staging`/`deploy-production` speichern. | G1 (API/Hook) |
| P2.2 | Manuelle Dashboard-Deploys organisatorisch auf dokumentierten Notfall-Rollback beschränken (bereits Regel in #448) und jeden Notfall unmittelbar in #448 mit Render-Deploy-ID registrieren. | G1 (manuell) |
| P2.3 | Geregelter Nachhol-Pfad: Option im Deploy-Workflow, einen bereits live laufenden, freigegebenen SHA **ohne erneuten Hook-Aufruf** nur als kontrollierte Ressource zu registrieren (mit eigener Freigabe-ID, Health-Nachweis), damit Dauer-Drift aufgelöst werden kann, ohne Regeln zu umgehen. | G7 |
| P2.4 | Prüfen, ob der Render-Plan Audit-Logs oder Rollen-/Berechtigungsbeschränkungen für Deploys bietet; falls ja, aktivieren. | G1, G11 |
| P2.5 | Optional: Required Reviewer auf `deploy-production` (zweites Konto des Eigentümers oder unabhängige Person, sobald verfügbar). | G8 |

## Phase 3 — Abschlusskriterien für #544 (Vorschlag)

1. Phase 0 abgeschlossen; jede historische Episode hat Trigger und Zeitpunkt oder ist begründet als nicht klärbar markiert.
2. P1.1–P1.3 gemergt und mindestens 7 Tage ohne Drift und ohne Watch-Fehler.
3. Aktueller Live-Stand beider Umgebungen = letzte kontrollierte, freigegebene Deployment-Ressource (voller SHA).
4. Gesonderte Schließungsfreigabe des Eigentümers in #544.

#448 bleibt unabhängig davon offen, solange die G4-Regeln gelten.
