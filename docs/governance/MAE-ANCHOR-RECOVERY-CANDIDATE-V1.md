# Anchor-Wiederherstellung V1 (Anchor Recovery): Kandidat

Datum: 2026-12-30. Baut auf dem Übermittlungsjournal V1 auf (gleicher Branch).

**IMPLEMENTED_CANDIDATE / TESTED_SYNTHETIC / NOT VERIFIED / NOT OPERATIONALLY ENFORCED.** Kein echter Anchor, kein Schlüssel, kein Netzwerk, keine Datenbank.

## 1. Problem

Ging die Anchor-Bestätigung nach einem dauerhaften Commit verloren, blieb der Anchor zurück. Danach war weder ein Abschluss noch eine Abstimmung möglich, denn beide verlangen einen Anchor am exakten Tip. Bisher half nur ein Test-Trick.

## 2. Verfahren

1. Der Eigentümer entscheidet über genau eine Lücke. Die Entscheidung nennt **beide Enden**: wo der Anchor steht und bis zu welchem Ledger-Tip er folgen soll.
2. Die Position des Anchors wird signiert gelesen und gegen die eigene Historie des Ledgers nachgerechnet.
3. Ein START-Eintrag mit dem Rohbeleg wird dauerhaft gespeichert, **bevor** sich der Anchor bewegt.
4. Der Anchor folgt den bereits festgeschriebenen Ereignissen einzeln. Jeder signierte Beleg wird gespeichert.
5. Eine neue Lesung muss den Tip zeigen; erst dann folgt DONE.

Das Ledger ändert sich nie: kein Ereignis, kein Zustand, kein Intent, kein Journaleintrag. Das Ergebnis `ANCHOR_RECOVERED_NO_PERMISSION` erlaubt nichts; jede Nutzung braucht eine neue vollständige Prüfung.

## 3. Anhalten statt reparieren

| Lage | Ergebnis |
|---|---|
| Anchor weiter als das Ledger | `STOP_LEDGER_BEHIND_ANCHOR` (Verdacht auf Rollback) |
| Anchor zeigt eine andere Historie | `STOP_ANCHOR_FORK` |
| Anchor steht hinter dem zuletzt festgehaltenen Schritt dieser Wiederherstellung | `STOP_ANCHOR_REGRESSED` (Verdacht auf zurückgesetzten Anchor; vorher wurde er still erneut vorgezogen oder „bereits erledigt“ gemeldet) |
| Tip oder Startpunkt weicht von der Entscheidung ab | abgelehnt, neue Entscheidung nötig |
| Offener Consume-Intent | abgelehnt |
| Lücke größer als 16 Ereignisse | abgelehnt, eigene Analyse nötig |
| Unterbrechung | mit **derselben** Entscheidung fortsetzbar |
| Gleiche Entscheidungs-ID, anderer Inhalt | abgelehnt |

## 4. Nachweise und Grenzen

18 Testmethoden im Modul `config/test_merge_authorization_anchor_recovery.py`; 21 absichtliche Defekte erkannt. Alle Ergebnisse stammen vom Autor und sind nicht unabhängig reproduziert.

- Die Prüfung der Eigentümerentscheidung ist eine übergebene Funktion; ein signiertes Format fehlt.
- Weicht der Anchor durch Rollback oder Fork ab, gibt es bewusst kein automatisches Verfahren.
- Der Referenzspeicher hat jetzt Schema-Version 4; es existieren nur Testdateien.

Kein Befund wird geschlossen. H-01, S-01, S-03, S-04, S-05, S-06, M-03, RR-14 und RR-15 bleiben offen.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
