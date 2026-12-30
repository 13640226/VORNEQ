# PR #943 — Dauerhafter Speicher und Intent-Journal: Referenzkandidat V2

Datum: 2026-12-30. Parent `66ed91efb692ab63cfc4a08a0978cdd80aab0802`. Beobachteter main `66ab3b9abee17e4b44cb7228c3d9782d6b8c5b9a`. Ersetzt den nie gepushten Patch V1 (SHA-256 `03a598d2…bd0d8`).

**IMPLEMENTED_CANDIDATE / TESTED_SYNTHETIC / NOT VERIFIED / NOT OPERATIONALLY ENFORCED.** Kein PostgreSQL, keine Migration, kein Django-Modell, keine Änderung an Signer, Anchor, Observer, Workflow, Status, Ruleset, Merge oder Deploy. Ledger-Modell, Anchor-Gate und Koordinator sind unverändert.

## 1. Inhalt

`scripts/merge_authorization_durable_store.py` implementiert den `LeasedLedger`-Vertrag auf einer lokalen SQLite-Datei. SQLite liefert echte Transaktionen und echtes Verhalten bei Prozessabbruch ohne Server. Es ist eine Referenz für den Vertrag, kein Vorschlag für Production.

Jede Revision bindet den vollständigen Inhalt aller entscheidungsrelevanten Tabellen. Ein externer Witness erfährt die nächste Revision **vor** dem lokalen Commit (`prepare`) und bestätigt sie **danach** (`confirm`). Erst dann erhält der Aufrufer eine Antwort. Näheres: `PR943-REVISION-WITNESS-PROTOCOL-DESIGN-V1.md`. Offene Entscheidungen: `PR943-DURABLE-STORE-ADR-PROPOSAL-V1.md`.

## 2. Bedrohungsmodell des Speichers

| Akteur oder Ereignis | Ergebnis im Kandidaten |
|---|---|
| Prozessabbruch an einer Commit-Grenze | Zustand bleibt eindeutig; ein offener Intent sperrt weiter |
| Ältere Kopie zurückgespielt | `STORE_ROLLBACK_DETECTED` |
| Kopie weitergeschrieben und zurückgetauscht | `STORE_FORK_DETECTED` |
| Versehentliche oder gezielte Änderung einzelner Zeilen, auch ohne Trigger | `STORE_STATE_MISMATCH` |
| Dateischreiber berechnet alle Hashes neu, letzte Revision ersetzt | `STORE_FORK_DETECTED` |
| Dateischreiber hängt eine stimmige neue Revision an | `STORE_UNANNOUNCED_COMMIT` |
| Witness fehlt, antwortet fehlerhaft oder lehnt ab | Ablehnung, kein Commit |
| Akteur mit Schreibrecht auf Datei **und** Witness, oder kompromittierter Prozess | **nicht erkannt** |
| Witness gemeinsam mit dem Speicher zurückgespielt | **nicht erkannt** |
| Stromausfall, Datenträgerfehler | nicht getestet |

## 3. Prüfung der Befunde DS-01 bis DS-07

Zeilen beziehen sich auf `scripts/merge_authorization_durable_store.py` dieser Fassung. „Behoben" meint nur den Kandidaten; operativ bleibt jeder Befund OPEN.

### DS-01 — Integrität des materiellen Zustands: CONFIRMED
- **Nachweis an V1:** Ein einziges `UPDATE intent SET state='DEFINITIVELY_ABORTED'` entfernte die Sperre; der folgende Consume lief durch. Zusätzlich wurde eine angehängte gefälschte Revision beim nächsten `read` in den Witness übernommen.
- **Invariante:** Kein Zugriff liefert ein Ergebnis, wenn Tabelleninhalt, Revisionskette und Witness nicht übereinstimmen.
- **Korrektur:** Zeilen 263–322 und 359–396. Zustands-Digest über alle Tabellen, vollständige Neuberechnung der Kette, Vorankündigung beim Witness; unbekannte Tabellen werden abgelehnt.
- **Negativtests:** `StateCommitmentTests` (alle Trigger vorher entfernt).
- **Abnahmekriterium:** Jede Änderung ohne Witness-Zugriff wird vor jeder Entscheidung abgelehnt.
- **Restrisiko:** Akteur mit beiden Berechtigungen; Aufwand wächst linear mit der Historie (Referenz, nicht optimiert).

### DS-02 — Befugnis zum Schließen eines Intents: CONFIRMED (an der Speichergrenze)
- **Nachweis an V1:** Eine spätere Lease eines fremden Vorgangs (Fence 4) konnte den Intent mit Fence 3 abbrechen. Der normale Koordinator löst das nicht aus.
- **Invariante:** Nur dieselbe lebende Lease, die den Intent schrieb, darf ihn abbrechen, und nur mit bewiesenem Nicht-Commit.
- **Korrektur:** Zeilen 500–507 und 616–630. Bindung an Scope, Generation, Fence und Operation; dieselbe Bindung gilt für Intent und CONSUME-Append. Beweis: Schreibsperre, bezeugter Speicher, unveränderter Tip und fehlendes Ereignis in einer Transaktion.
- **Negativtests:** `AbortAuthorityTests` (neue Lease, falscher Fence, andere Operation, Zeitablauf, unklare Commit-Antwort, spätere Lease mit altem Ereignis).
- **Abnahmekriterium:** Zeitablauf oder neue Lease entfernt nie eine Sperre.
- **Restrisiko:** Ein verwaister Intent sperrt den Stream dauerhaft. Administrativer Abschluss: ADR, Entscheidung 4, nicht implementiert.

### DS-03 — Seiteneffekt beim Lesen: CONFIRMED
- **Nachweis an V1:** `read` hat den Witness nachgeführt.
- **Invariante:** Lesen ändert weder Datei noch Witness.
- **Korrektur:** Zeilen 336–357. Lesezugriffe sind durch SQLite selbst schreibgeschützt und melden `STORE_RECONCILIATION_REQUIRED`. Nachführen erfolgt nur ausdrücklich über `reconcile_witness` (398) oder als Teil einer Schreiboperation.
- **Negativtests:** `ReadPurityTests`.
- **Abnahmekriterium:** Datei-Bytes und Witness sind nach allen Lesezugriffen identisch.
- **Restrisiko:** Nach einem Absturz darf SQLite beim Öffnen das Journal eines toten Schreibers zurückrollen. Das stellt den letzten Commit her, ist physisch aber ein Schreibvorgang.

### DS-04 — Unabhängigkeit des Witness: CONFIRMED, OPEN
- **Nachweis:** Der Witness ist nur ein Test-Double im selben Prozess.
- **Invariante:** Eine fehlende, fehlerhafte oder ablehnende Antwort ist nie eine Zustimmung.
- **Korrektur:** Zeilen 130–176 (Vertrag, strenge Prüfung der Antworten) und Protokollentwurf. Kein Dienst, keine Schlüssel, keine Authentisierung implementiert.
- **Negativtests:** `WitnessAnswerTests`.
- **Abnahmekriterium:** siehe Protokollentwurf, Abschnitt 6.
- **Restrisiko:** Unabhängigkeit und Dauerhaftigkeit sind vollständig unbewiesen.

### DS-05 — Semantik des Idempotenzkonflikts: CONFIRMED, Semantik OPEN
- **Nachweis:** V1 lehnte gleiche Request- mit anderer Payload-Digest ab, protokollierte das aber nicht. Der Vertrag V2.2 verlangt für „gleiches Tupel, andere Payload" ein Konfliktereignis und zählt zugleich den Fence zur Payload. Damit wäre jede Wiederholung unter neuer Lease zwangsläufig ein Konflikt.
- **Invariante:** Kein Wiederauftreten eines Tupels ändert den Autorisierungszustand.
- **Korrektur:** Zeilen 581–614. Alle Fälle werden abgelehnt und getrennt protokolliert: `REQUEST_MISMATCH`, `PAYLOAD_ONLY_MISMATCH`; die exakte Wiederholung ohne Konflikteintrag.
- **Negativtests:** `ConflictMatrixTests` (Request, Payload, Scope, Generation).
- **Abnahmekriterium:** Vertragstext klärt, ob `PAYLOAD_ONLY_MISMATCH` ein Sicherheitsereignis ist.
- **Restrisiko:** Der Koordinator gibt für alle Fälle denselben allgemeinen Code zurück.

### DS-06 — Herkunft der Uhr-Epoche: CONFIRMED, OPEN
- **Nachweis:** Der Konstruktor prüft nur das Format.
- **Invariante:** Eine ersetzte Epoche kehrt nie zurück; innerhalb einer Epoche läuft die Uhr nie rückwärts.
- **Korrektur:** Zeilen 484–498, dauerhaftes Epochenregister mit Höchststand.
- **Negativtests:** `ClockEpochTests`, `LeaseTests`.
- **Abnahmekriterium:** Vertrauenswürdige Quelle der Epoche mit Nachweis (RR-15).
- **Restrisiko:** Wiederverwendung der aktuellen Epoche bei größerem Uhrwert bleibt unerkannt; der Fence verhindert dann weiterhin doppelte Schreibrechte. Eine falsch gesetzte neue Epoche sperrt die richtige aus (Verfügbarkeit). RR-15 bleibt OPEN.

### DS-07 — Übertragbarkeit auf PostgreSQL: CONFIRMED, OPEN
- **Nachweis:** Isolation, Serialisierungswiederholung, Zeilensperren, ACL, Pooling, Replikation, Failover, Backup und Umgebungsidentität sind mit SQLite nicht prüfbar.
- **Invariante:** SQLite-Ergebnisse werden nie als PostgreSQL-Nachweis geführt.
- **Korrektur:** keine; benötigt eigene DATABASE-/LAB-Freigabe.
- **Negativtests:** `test_non_serializable_request_leaves_no_trace` prüft nur die Ablehnung im Vertrag.
- **Abnahmekriterium:** Eigener Adapter mit Nebenläufigkeits-, Failover- und Restore-Tests auf isoliertem PostgreSQL.
- **Restrisiko:** vollständig offen.

## 4. Nachweise und Grenzen

- Lokaler Lauf mit den Hash-gebundenen CI-Lockdateien auf Python 3.11.18, 3.12.3 und 3.14.6: 315 Governance-Tests, 0 Fehler, 0 übersprungen (Parent 228, neu 87).
- Alle bestehenden ConsumeTests- und RecoveryTests-Szenarien laufen unverändert auf dem Speicher.
- Echte Kindprozesse enden mit `os._exit` vor und nach Ankündigung, Commit und Bestätigung sowie bei Post-Anchor und Completion. Kein zweiter Consume.
- 49 absichtliche Defekte wurden erkannt. Das zeigt Testempfindlichkeit, keine Fehlerfreiheit.
- Alle Ergebnisse stammen vom Autor des Kandidaten und sind nicht unabhängig reproduziert. Die CI eines späteren Commits ist gesondert zurückzulesen.

Offen bleiben H-01, S-01, S-03, S-04, S-05, S-06, M-03, RR-14 und RR-15. Dieses Dokument schließt keinen Befund.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `PHASE_1=FAIL`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
