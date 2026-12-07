# ADR-022 — Ledger pro Umgebung in der Anwendungsdatenbank (Architecture B)

Status: **Angenommen (Architektur)** — Owner-Entscheidung 2026-12-07. Die Umsetzung erfolgt schrittweise. Jeder Schritt mit Live-Wirkung braucht eine Owner-Freigabe.

## Entscheidung (Owner)
- Staging und Production haben je eine eigene PostgreSQL-Datenbank. Darin liegt der Ledger, getrennt durch eine eigene DB-Rolle.
- **Budget getrennt pro Umgebung.** Das bisherige gemeinsame Budget (Shared Ledger DB) entfällt.
- Anwendung und Ledger nutzen dieselbe DB. Dadurch können `AIChatRequestGuard`, Job und Reservierung in **einer** Transaktion geschrieben werden.
- Bestehende Mechanismen bleiben unverändert: `AIChatRequestGuard`/Idempotenz, `UNCERTAIN`, Provider-Reconciliation, kein Retry nach Dispatch, Emergency Stop.
- Production-Chat bleibt geschlossen, bis eine ausdrückliche Freigabe erteilt wird.
- Für jede Umgebung wird möglichst ein eigenes Provider-Projekt mit eigenem API-Key genutzt. Die Summe der Umgebungsbudgets bleibt unter dem Limit beim Provider.

## Abweichung vom Vorschlag „eigenes Financial Schema“
Django unterstützt PostgreSQL-Schemas pro App nicht nativ (Workarounds über `search_path` oder `db_table`-Tricks). Die gleiche Isolation entsteht ohne diese Workarounds durch zwei Maßnahmen:
1. Die Ledger-Tabellen (`ai_ledger_*`) gehören einer eigenen Rolle `vorneq_ledger_owner`.
2. Die App-Rolle erhält nur `SELECT, INSERT, UPDATE` auf diese Tabellen, kein `DELETE` und kein `TRUNCATE`. Append-only wird zusätzlich durch einen Trigger erzwungen, der `DELETE` auf Reservierungen verbietet.

Ein separates Schema ist später ohne Datenverlust nachrüstbar.

## Schritte
| Schritt | Inhalt | Live-Wirkung |
|---|---|---|
| 1 (dieser PR) | `ledger_reconciliation_report`: nur lesend (READ ONLY-Transaktion). Prüft Kontosummen gegen Zeilen, offene `RESERVED`/`UNCERTAIN`-Einträge und einen SHA-256-Digest | keine |
| 2 | Code-Modus `VORNEQ_AI_LEDGER_MODE=local`: Ledger-Modelle auf `default`, Migrationen auf `default`. Default bleibt `shared`. Ein gemeinsamer Transaktionspfad für Guard + Reservierung | keine (Default aus) |
| 3 | Befehl `ledger_copy_to_local`: kopiert die Daten **einer** Umgebung. Bricht ab, wenn der Bericht `move_ready=false` meldet. Vergleicht den Digest vor und nach dem Import. Beim Import werden keine Daten gelöscht | Owner-Freigabe |
| 4 | Staging umstellen (`mode=local`) + Smoke-Test + Bericht in der neuen DB | Owner-Freigabe |
| 5 | Production analog. Erst danach wird der alte Ledger auf schreibgeschützt gesetzt. Gelöscht wird er frühestens nach 30 Tagen und nur mit Freigabe | Owner-Freigabe |

## Voraussetzungen vor Schritt 3
- Der Bericht auf der heutigen Ledger-DB meldet `move_ready: true`. Offene `RESERVED`-/`UNCERTAIN`-Einträge werden vorher mit den Provider-Abrechnungen abgeglichen (manuell, protokolliert).
- Migrationsstand und Backup jeder Ziel-DB sind geprüft. Ein Restore wurde einmal getestet.
- Rollback: `VORNEQ_AI_LEDGER_MODE=shared`. Der alte Ledger bleibt bis Schritt 5 unverändert, und zwar ab dem Moment des Kopierens nur noch lesbar.

## Gemeinsame Kostenkontrolle beider Umgebungen
- Pro Umgebung gibt es ein internes Budget mit Tageslimit (`staging_policy.budget_config_valid`).
- Beim Provider gilt ein hartes Limit pro Projekt bzw. Key, falls der Provider das anbietet. Sonst gibt es dort nur eine Warnschwelle, und die interne Grenze bleibt maßgeblich.
- Regel: Budget(Staging) + Budget(Production) ≤ Gesamtlimit des Owners.
