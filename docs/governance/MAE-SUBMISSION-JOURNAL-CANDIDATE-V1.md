# Übermittlungsjournal V1 (Submission Journal): Kandidat

Datum: 2026-12-30. Basis: main `18396712612125750e436d75ae284afdde07f203`. Branch `feat/mae-submission-journal-v1`.

**IMPLEMENTED_CANDIDATE / TESTED_SYNTHETIC / NOT VERIFIED / NOT OPERATIONALLY ENFORCED.** Kein GitHub-Aufruf, keine Merge-Übermittlung, kein echter Observer, keine PostgreSQL, keine Migration. Das Journal ist Nachweis, nie Berechtigung; jedes Ergebnis hat `submission_authorized=false`.

## 1. Zweck

Das Journal hält dauerhaft fest, dass genau eine Übermittlung zu einer verbrauchten Autorisierung **beabsichtigt** war, bevor sie stattfinden könnte. Es schließt die im Ergebnis-Kandidaten benannte Lücke: MERGED und MERGE_FAILED nimmt der Speicher jetzt nur noch an, wenn ein offener, passender Journaleintrag existiert.

## 2. Zustände

Journalzustände sind vom Lebenszyklus der Autorisierung getrennt.

| Zustand | Bedeutung | Folgezustände |
|---|---|---|
| PREPARED | Bindung festgelegt, nichts übermittelbar | SUBMISSION_INTENT_RECORDED |
| SUBMISSION_INTENT_RECORDED | eine Anfrage könnte unterwegs sein | UNCERTAIN, PENDING, RECONCILED |
| SUBMISSION_UNCERTAIN | Antwort verloren | PENDING, RECONCILED |
| OBSERVATION_PENDING | unabhängige Beobachtung läuft | RECONCILED |
| RECONCILED | Ergebnis steht fest | – |

Ab SUBMISSION_INTENT_RECORDED führt kein Weg zurück. PREPARED darf nach einem Abbruch mit **neuer** Endprüfung fortgesetzt werden, weil noch nichts gesendet werden konnte.

## 3. Schema im Vergleich zum Auftrag

Alle vorgeschlagenen Felder sind vorhanden. `authorization_id`, Repository, PR, Head und Base stehen im gebundenen `scope`; `generation_id` heißt wie im Ledger `generation`; `created_at` ist `created_ms`. Zusätzlich: `merge_method`, `sequence`, `lease_fence`, `evidence_digest`.

`submission_digest` enthält bewusst keine Zeit. Eine identische Wiederholung ergibt dadurch dieselbe Übermittlung.

## 4. Invarianten und Nachweise

| Invariante | Durchsetzung | Tests |
|---|---|---|
| Höchstens eine Übermittlung je Consume | eindeutiger Index, eine Bindung je Kette | `IntentTests`, `StoreTests`, Nebenläufigkeit |
| Identische Wiederholung ohne Wirkung | Rückgabe nur zur Abstimmung | `test_identical_retry…` |
| Gleicher Schlüssel, anderer Inhalt | Ablehnung | `test_request_that_was_not_consumed…`, `test_key_is_unique…` |
| Exakte Bindung | Vergleich mit dem CONSUME-Ereignis im Speicher | `StoreTests` |
| Unklar ist nie gescheitert, keine automatische Wiederholung | kein Rückweg, eigene Codes | `ReconciliationTests`, `FailureTests` |
| Manipulation, Rollback, veralteter Checkpoint | Hash-Kette, Zustands-Digest, Witness, Exact-Tip-Anchor | `ChainTests`, `IntentTests` |
| Ergebnis und Abstimmung gemeinsam | eine Transaktion im Speicher | `test_outcome_and_reconciliation…` |

Vor dem Intent werden Anchor, unabhängige Endbeobachtung, SHA-Widerruf, Ablauf und Abbruchwünsche unter neuer Lease erneut geprüft.

## 5. Offene Punkte

1. **Eigentümerentscheidung:** Nach administrativem Abschluss (RECOVERY_CLOSED) blockiert ein offener Journaleintrag weiterhin jede neue Autorisierung für **denselben** Head, weil die Anfrage noch wirken könnte. Ausweg ist ein neuer Commit. Ein belegter Abschluss des Journaleintrags ist nicht entworfen.
2. Zwischen Intent und realer Annahme durch GitHub bleibt RR-14 offen.
3. Ein echter Worker müsste direkt nach dem Intent unter derselben Lease senden. Der Kandidat gibt die Lease frei und sendet nichts.
4. Schema-Version des Referenzspeichers steigt auf 3. Eine Überführung alter Dateien gibt es nicht; es existieren nur Testdateien.
5. Anchor-Nachholung, unabhängiger Observer, EXPIRED, SUPERSEDED und PostgreSQL fehlen.

H-01, S-01, S-03, S-04, S-05, S-06, M-03, RR-14 und RR-15 bleiben offen. Der Merge von PR #943 hat keinen dieser Befunde geschlossen.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
