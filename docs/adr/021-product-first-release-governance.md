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

Cache: Ein positives Ergebnis gilt 10 Minuten, ein negatives 30 Sekunden. Wird CI oder Security Audit desselben SHA später erneut ausgeführt und schlägt fehl, schließt Chat spätestens nach 10 Minuten. Der Emergency Stop bleibt der sofort wirkende Notschalter.

### 4. Worker: Liveness getrennt von Verarbeitungsfreigabe
- **Liveness:** Loop und Heartbeat. Dafür ist keine Freigabe nötig.
- **Job-Claim** erfordert alle folgenden Bedingungen:
  1. Owner-Schalter `VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED`;
  2. erfolgreichen Startup-Preflight: SHA-Bindung `VORNEQ_IMAGE_WORKER_RELEASE_SHA == RENDER_GIT_COMMIT`, Schema, PostgreSQL 18, Lease-Schema, Ledger-Unabhängigkeit;
  3. eine Cutover-Barriere: kein Legacy-RUNNING-Job (`fencing_token=0`). Verbindlich geprüft **innerhalb der Claim-Transaktion**, nachdem der Kandidat gesperrt ist; die Prüfung pro Poll liefert nur den IDLE-Grund;
  4. die bestehenden Worker-/Paid-Gates und die Worker-Client-Prüfung des Ledgers.

Der Schalter hebt nur den früheren *bedingungslosen* Hold auf.

> **Statusvermerk (2026-12-11):** Der nachstehende historische Entwurf R1 wurde durch den Owner inhaltlich angenommen: [OWNER-DEC-ADR021-R1-20261211-01](https://github.com/13640226/VORNEQ/pull/830#issuecomment-7634753560), Head `5abc2257f1957153fd0a943e1a5e4a6d764e16cd`, ADR-Blob `fcb60608bfc4e6cbda09811cd2de051833b738ec`. Die nachstehende angenommene Fassung bleibt unverändert. Die gesonderte Merge-Freigabe MERGE-830-20261211-01 erteilte keine operative Freigabe. Alle neun Zuordnungen bleiben offen; keine Risikoakzeptanz; R2 Operational Qualification = HOLD; LIVE_RELEASE_HOLD = PRESERVED; DEPLOY_GO = NO.

## Nachtrag 1 (Entwurf zur Owner-Prüfung, 2026-12-11): Geltungsbereich von AACEF-02 und AACEF-03

Dieser Nachtrag bleibt ein Entwurf bis zur ausdrücklichen inhaltlichen Annahme durch den Owner. Eine SHA-gebundene Merge-Freigabe ist davon getrennt und ersetzt weder die inhaltliche Annahme noch eine operative Autorisierung, unabhängige Verifizierung oder Risikoakzeptanz. Historische Befunde (insbesondere C02, SC_07, GOV_BREACH_01) werden nicht als behoben erklärt; der Owner ist kein unabhängiger Reviewer. Kein Widerruf früherer gültiger Entscheidungen. `LIVE_RELEASE_HOLD = PRESERVED`; `R2 Operational Qualification = HOLD`; `DEPLOY_GO = NO`.

**Befund.** Die historische Suche auf `main` @ `c859aae` und die erneute Suche (`git grep -i AACEF`) auf `b1c1090c724ac37aa1848e9fcd775370b355d4ba` fanden AACEF-Bezüge nur in diesem ADR. Das ist keine Aussage über die Vollständigkeit externer AACEF-Unterlagen oder früherer Owner-Entscheidungen; deren Inhalt ist hier nicht unabhängig verifiziert. Die maßgeblichen Originalklauseln von AACEF-02/03 und ihre Rangfolge sind nicht authentifiziert; dieser Entwurf belegt weder historische Geltung noch deren Aufhebung. Eine rechtliche, vertragliche oder zertifizierungsbezogene Prüfung ist damit nicht erfolgt. Konkrete bindende Anforderungen bleiben im jeweiligen Umfang bestehen; wenn eine für eine Hochrisiko-Operation tatsächlich erforderliche Zuordnung oder ein erforderlicher Nachweis fehlt, bleibt genau diese Operation im HOLD. Die offene Nachweisübersicht ersetzt keine bestehende Pflicht und begründet keine neue.

**Kein Widerruf.** Dieser Nachtrag erläutert ausschließlich den bereits geltenden Anwendungsbereich von ADR-021 §1 und §2 sowie der mit PR #620 wirksam gewordenen prospektiven Regel für gewöhnliche Entwicklung. Er ersetzt oder widerruft keine konkrete AACEF-02/03-Bestimmung, frühere gültige Entscheidung oder höherrangige Verpflichtung.

**Erläuterung des geltenden Anwendungsbereichs (keine neue Ersetzung).**
| Bereich | Status nach diesem Nachtrag |
|---|---|
| AACEF als **allgemeine Vorbedingung** für Arbeiten der Klassen „Niedrig“ und „Mittel“ (UI, Workspace, Music Studio, Game Studio, Creation Core, Dokumentation, Tests, Refactoring, Features hinter Default-aus-Schaltern) | Für gewöhnliche Arbeiten niedrigen und mittleren Risikos gilt bereits die risikobasierte Regel des ADR-021 §1: Allein historische AACEF-Forschung oder ein pauschales internes Review-Erfordernis ist kein zusätzlicher allgemeiner Freigabevorbehalt. Diese Erläuterung schafft keine neue Ausnahme und hebt keine konkret anwendbare Verpflichtung auf. Alle übrigen anwendbaren Kontrollen nach §1 bleiben erhalten: grüne Required Checks, Selbst-Review, SHA-gebundener Owner-Merge, bei mittlerem Risiko gezielte Fail-closed-Tests und Rollback-Hinweis sowie alle konkreten technischen Schutzmaßnahmen. |
| AACEF-Bestimmungen zu **Hoch-Risiko-Operationen** (Tabelle unten) | **Gelten weiter**, soweit sie früher gültig beschlossen wurden. Die Tabelle dient ausschließlich der offenen Nachweis- und Zuordnungsübersicht. Vor einer betroffenen Operation bleiben alle bereits geltenden, konkret anwendbaren Freigabe- und Nachweispflichten unverändert zu erfüllen; fehlende erforderliche Nachweise begründen HOLD für genau diese Operation. Die Tabelle selbst schafft weder eine neue allgemeine Freigabepflicht noch einen Erlass. |
| Externer Reviewer aus Vertrag, Gesetz oder Zertifizierung | Unverändert (§1). |
| Forschungsarbeit in Track D (AACEF-Lab, Gate D/Q/E, CR, PQC, D-Series) | `PARKED`. Die Nachweise bleiben erhalten. PARKED allein begründet keinen pauschalen Entwicklungsstopp und ist weder Behebung noch Risikoakzeptanz. `LIVE_RELEASE_HOLD = PRESERVED`, `R2 Operational Qualification = HOLD`, C02 und konkrete Release-/Sicherheits-Gates bleiben unberührt. |

| Hoch-Risiko-Operation | Bestehende technische Kontrollen, geltende Freigabepflichten oder ausdrücklich als Vorschlag gekennzeichnete Maßnahmen | AACEF-Zuordnung (offene Nachweisübersicht) |
|---|---|---|
| Merge nach `main` **mit tatsächlich hochriskantem Inhalt** | Ruleset 28308775 (Required Checks, kein Bypass, kein Force Push) + `merge-authorization` (Owner-Freigabe gebunden an SHA); diese Merge-Kontrollen gelten auch für niedrige und mittlere Risiken, ohne deren Risikoklasse zu erhöhen. | offen |
| Production-Deploy | `deploy.yml` / Render-Deploy nur durch den Owner; Auto-Deploy muss aus bleiben (Ist-Zustand separat nachweisen); Chat-Release nur für getesteten `main`-SHA (§3) | offen |
| Live-Migration / Production-DR | `migrate-staging.yml` und `migrate-production-db.yml`: C02-Hard-Stop (`if: false`). `migrate-production.yml`: manueller Start und unveränderter Fail-closed-Target-Guard (`scripts/db_target_guard.py`); keine Schreibfreigabe. Gesonderte technische Qualifikation und zielgebundene Owner-Autorisierung erforderlich. | offen |
| Bezahlte Provider-Calls und Budgets | Fail-closed Ledger, Staging-Budget-Validator mit Sicherheitsmaxima, Emergency Stop, kein Retry nach Dispatch, `UNCERTAIN` | offen |
| Bezahlte Image-Verarbeitung | Worker-Preflight (SHA-Bindung), Cutover-Barriere in der Claim-Transaktion, Owner-Schalter, Ledger-Worker-Client-Prüfung | offen |
| Ledger-Umzug (ADR-022, PR #820 noch nicht in `main`) | Bestehende Ledger-Kontrollen bleiben erhalten; Abgleichsbericht `move_ready`, Schreibstopp, Digest-Prüfung, idempotenter Rollback, DB-Rechte und -Trigger sind vorgeschlagene, separat zu qualifizierende Voraussetzungen, keine bereits nachgewiesenen Main-Kontrollen. | offen |
| Secrets, ACL, DB-Rollen, Nutzerdaten löschen oder exportieren | Owner-Freigabe (Klasse „Hoch“, §1); technische Zugriffskontrollen bleiben bestehen. | offen |
| Ruleset-Änderungen | Gesonderte schriftliche Owner-Freigabe nach §1 mit Umfang, Rollback und Kostenrahmen; keine Änderung oder Umgehung durch diesen Nachtrag. | offen |
| Sicherheitskritische CI-Berechtigungen, Tenant-/Actor-Autorisierung | Gesonderte eng begrenzte Owner-Freigabe und technische Nachweise gemäß bestehender Governance; keine Aufhebung von Secrets-, Isolation-, Autorisierungs- oder Audit-Kontrollen. | offen |

`offen` ist weder ein PASS noch ein Erlass einer einschlägigen Hoch-Risiko-Bedingung. Die Zuordnung darf nicht als pauschaler HOLD für gewöhnliche Code-Merges missverstanden werden.

**Gewöhnliche Entwicklung** in UI, Workspace, Music Studio, Game Studio, Creation Core, Dokumentation und Tests fällt nur insoweit unter die Klassen „Niedrig“ und „Mittel“, wie der konkrete Änderungsumfang diese Einordnung tatsächlich rechtfertigt. Sie hängt nicht pauschal vom Abschluss historischer Forschung ab. Konkrete anwendbare technische, rechtliche, vertragliche, zertifizierungsbezogene oder frühere gültige Anforderungen bleiben unabhängig davon bestehen, ob ihre Quelle im Repository liegt; ihre Relevanz ist im jeweiligen Umfang zu prüfen.

**Nicht erlaubt.** Ein offener Befund wird nicht dadurch geschlossen, dass man die Risikoklasse ändert. Track D bleibt `PARKED`, und `PARKED` bedeutet weder Behebung noch Risikoakzeptanz. Fehlt bei einer Hoch-Risiko-Operation ein nach bestehender Regel tatsächlich erforderlicher Nachweis, gilt HOLD für genau diese Operation. Als Vorschlag bezeichnete Maßnahmen werden dadurch nicht zu bereits geltenden Freigabebedingungen.

**Bezug.** Dieser Nachtrag bestätigt die bestehenden Owner-Entscheidungen `OWNER-DEC-REVIEWER-REMOVAL-01` (2026-11-04) und `OWNER-DEC-DIRECT-MERGE-NO-INDEPENDENT-REVIEW-01` (2026-11-06). Er ersetzt sie nicht. Neue Schemas, Register, Manifeste oder Qualifikationsstufen entstehen nicht.

## Restrisiken
- Cutover: Gegen einen *gleichzeitig* laufenden Legacy-Worker (alter Code, ohne gemeinsamen Lock) gibt es keine vollständige Atomarität. Ein Job kann trotzdem nie doppelt geclaimt werden, denn der Claim nutzt `FOR UPDATE SKIP LOCKED` und Fencing. Gegenmaßnahme im Betrieb: Der Worker-Deploy ersetzt den alten Prozess, und der Schalter für die Verarbeitung bleibt während des Cutovers aus.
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
