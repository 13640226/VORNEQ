# ADR-021 — Product-First Release Governance

Status: **Angenommen** — Owner-Entscheidung vom 2026-12-07 (Hamid Reza Asadian Dehaghani), Review von PR #819
Datum: 2026-12-07

## Kontext
- VORNEQ ist ein Ein-Personen-Projekt ohne verfügbaren unabhängigen menschlichen Reviewer.
- Im Repository wurde keine rechtliche, vertragliche oder zertifizierungsbedingte Quelle für eine allgemeine Pflicht zum externen Review gefunden. Die Pflicht war interne Projektpolitik (AACEF, Gate D/Q/E).
- Die Chat-Freigabe war an einen SHA-Pin gebunden. Jeder gültige Deploy sperrte Chat erneut (`LEGACY_SHA_MISMATCH`).
- Der Image-Worker hatte einen unaufhebbaren Hold und beendete sich bei jedem Start. `|| sleep infinity` verdeckte das.

## Entscheidung

### 1. Risikoklassen
| Klasse | Umfang (abschließend) | Kontrolle |
|---|---|---|
| **Niedrig** | UI/Templates/CSS/Übersetzungen; Dokumentation; Refactoring ohne Verhaltensänderung; Tests; Inventar/Manifest-Prüfung; Regression; Synthetic LAB; Mock-Provider; isolierte Recovery-/Restore-Proben ohne Produktionsdaten; Performance-Messung; Formal Discovery; CI-Workflows ohne Secrets oder Deploy-Rechte | Grüne Required Checks + Selbst-Review im PR + Owner-Merge (`OWNER-AUTH-MERGE`). **Kein externer Review.** |
| **Mittel** | Neue Features hinter Default-aus-Schalter; Änderungen an Gates, Budget-Validierung, Worker-Logik; Abhängigkeits-Updates | Wie „Niedrig“ + gezielte Tests für die Fail-closed-Pfade + Rollback-Hinweis im PR |
| **Hoch** | Production-Deploy; Live-Migration; Aktivierung bezahlter Provider-Calls oder Erhöhung von Budgets/Limits; Secrets, ACL, DB-Rollen; Löschung oder Export von Nutzerdaten; Änderungen am Ruleset | Eine gebündelte, schriftliche Owner-Freigabe (PR- oder Issue-Kommentar) mit Umfang, Rollback und Kostenrahmen |

Externer Review ist nur dort Pflicht, wo ein Vertrag, Gesetz oder eine Zertifizierung ihn ausdrücklich verlangt, und nur in dem dort genannten Umfang. Kein KI-Modell zählt als unabhängiger Reviewer.

### 2. Track D geparkt
AACEF, D-Series, PQC, Historical Evidence, CR2G–CR5 und Advanced Formal Qualification sind `PARKED`.
- Nachweise bleiben erhalten.
- PARKED ist weder Sicherheitsfreigabe noch Risikoakzeptanz.
- PARKED blockiert keinen Release.

### 3. Chat-Release ohne SHA-Pin, aber nur für getestete main-Commits
Mit `VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=true` gilt der deployte SHA als Release, wenn **alle** Bedingungen erfüllt sind:
- Service-ID, Umgebung und `DEBUG=False` stimmen;
- der SHA ist von `main` erreichbar (GitHub compare `ahead`/`identical`);
- die push-Läufe `CI` **und** `Security Audit` dieses SHA auf `main` sind `success`.

Fehlt `VORNEQ_AI_DEPLOY_READ_TOKEN` oder ist GitHub nicht erreichbar, bleibt Chat gesperrt (fail-closed). Ein Branch-, PR- oder roter Commit kann Chat daher nicht aktivieren, auch wenn er manuell auf Render deployt wurde.

### 4. Worker: Liveness getrennt von Verarbeitungsfreigabe
- **Liveness:** Loop und Heartbeat. Dafür ist keine Freigabe nötig.
- **Job-Claim** erfordert alle folgenden Bedingungen:
  1. Owner-Schalter `VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED`;
  2. erfolgreichen Startup-Preflight: SHA-Bindung `VORNEQ_IMAGE_WORKER_RELEASE_SHA == RENDER_GIT_COMMIT`, Schema, PostgreSQL 18, Lease-Schema, Ledger-Unabhängigkeit;
  3. eine Cutover-Barriere pro Poll: kein Legacy-RUNNING-Job;
  4. die bestehenden Worker-/Paid-Gates und die Worker-Client-Prüfung des Ledgers.

Der Schalter hebt nur den früheren *bedingungslosen* Hold auf.

## Restrisiken
- Wer Zugriff auf das Render-Dashboard hat, kann Env-Werte ändern. Das gilt genauso für den alten Pin. Gegenmaßnahme: Render- und GitHub-Konto mit 2FA, keine weiteren Mitglieder.
- Die GitHub-Prüfung hängt an einem Read-Token. Gegenmaßnahme: fine-grained Token, nur `actions:read` und `contents:read` für dieses Repository.

## Rechtliche Pflichten vor öffentlichem Launch
Technische Einschätzung, keine Rechtsberatung:
- Impressum (§ 5 DDG)
- Datenschutzerklärung (Art. 13 DSGVO)
- AVV mit Render und OpenAI (Art. 28 DSGVO)
- KI-Transparenzhinweis (AI Act, Art. 50)
- Löschkonzept
- AGB bei zahlenden Nutzern
