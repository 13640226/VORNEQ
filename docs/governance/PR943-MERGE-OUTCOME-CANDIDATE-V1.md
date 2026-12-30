# PR #943 — Endergebnis MERGED / MERGE_FAILED: Kandidat V1

Datum: 2026-12-30. Parent `9a235fd981821c2c567d1248b372f4c7d39d26fb`. Beobachteter main `66ab3b9abee17e4b44cb7228c3d9782d6b8c5b9a`.

**IMPLEMENTED_CANDIDATE / TESTED_SYNTHETIC / NOT VERIFIED / NOT OPERATIONALLY ENFORCED.** Kein GitHub-Aufruf, keine Merge-Übermittlung, kein echter Observer, kein Workflow, keine Datenbank. Jedes Ergebnis hat `submission_authorized=false`.

## 1. Regeln

| Von | Nach | Bedingung |
|---|---|---|
| CONSUMED | MERGED | signierte, abgeschlossene Beobachtung: exakter PR und Head gemergt |
| CONSUMED | MERGE_FAILED | signierte, abgeschlossene Beobachtung: `REJECTED_BY_GITHUB` oder `PR_CLOSED_UNMERGED` |
| CONSUMED | CONSUMED | Zeitüberschreitung, unklare oder nicht abgeschlossene Beobachtung |
| QUARANTINED | – | kein Ergebnis möglich; nur RECOVERY_CLOSED |
| MERGED, MERGE_FAILED | – | endgültig; späterer Widerruf ist nur ein Audit-Ereignis |

Der Aufrufer nennt nur den Versuch, nie das Ergebnis. Die Beobachtung ist an Repo, PR, Head, Consume-Ereignis, Übermittlungsbeleg, Request-Digest, Checkpoint, Lease und Nonce gebunden. Der rohe signierte Beleg wird dauerhaft gespeichert, **bevor** sich der Zustand ändert.

Eine neue Generation ist nach MERGE_FAILED möglich, nach MERGED für dasselbe Ziel nicht.

## 2. Auslegungen, die der Eigentümer kennen muss

1. **Ohne Übermittlungsbeleg kein Ergebnis.** `submission_digest` ist Pflicht. Ein Merge ohne Beleg im System (z. B. manuell) wird nicht als MERGED eingetragen; er wäre ein Governance-Vorfall. Ein Übermittlungsjournal gibt es noch nicht; darum ist dieser Weg heute nur synthetisch erreichbar.
2. **Merge auf abweichender Basis (RR-14).** Er wird wahrheitsgemäß als MERGED mit beobachteter Basis eingetragen und als `MERGED_BASE_DRIFT_OWNER_REVIEW` gemeldet. RR-14 bleibt OPEN. Beobachtete Basis meint den Stand von main unmittelbar vor dem Merge.
3. **Unklar ist nie gescheitert.** „PR noch offen" oder „keine Antwort" führt nie zu MERGE_FAILED, weil eine laufende Anfrage noch wirken könnte.
4. `attempt_settled` ist eine Aussage des Observers. Wie er sie belegt, ist nicht entworfen.

## 3. Änderungen

- `scripts/merge_authorization_ledger_model.py`: `OutcomeEvent`, Übergänge, `PROTOCOL_EVENTS`.
- `scripts/merge_authorization_outcome.py`: neuer Koordinator `record_outcome`.
- `scripts/merge_authorization_anchor_gate.py`, `merge_authorization_consume.py`, `merge_authorization_durable_store.py`: nehmen den neuen Ereignistyp mit denselben Fence- und Generationsprüfungen auf. Digests bestehender Ereignisse ändern sich nicht.
- `config/test_merge_authorization_outcome.py`; Registrierung in `scripts/ci_offline_tests.sh`.

## 4. Restlücken

- Bleibt nach dem Eintrag die Anchor-Bestätigung aus, lautet das Ergebnis `OUTCOME_COMMITTED_ANCHOR_UNCONFIRMED`. Ein Verfahren zum Nachholen des Anchors fehlt, ebenso bei Quarantäne und Abschluss.
- Ein CONSUMED ohne Übermittlung hat keinen automatischen Ausgang. Er sperrt das Ziel bis zu einer belegten Eigentümerentscheidung.
- Der rohe Beleg wird über die bestehende Vorfallablage unter dem Code `OUTCOME_OBSERVATION` gespeichert; auch ein abgelehnter Eintragsversuch kann dort einen Beleg hinterlassen.
- EXPIRED, SUPERSEDED, Übermittlungsjournal, echter Observer und PostgreSQL fehlen.

H-01, S-01, S-03, S-04, S-05, S-06, M-03, RR-14 und RR-15 bleiben offen.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `PHASE_1=FAIL`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
