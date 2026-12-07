# ADR-022 — Ledger pro Umgebung in der Anwendungsdatenbank (Architecture B)

Status: **Angenommen** — Owner-Entscheidungen vom 2026-12-07 (Review von PR #820). Die Umsetzung erfolgt in Schritten. Jeder Schritt mit Live-Wirkung braucht eine Owner-Freigabe.

## Owner-Entscheidungen
1. Architecture B mit **getrenntem Budget für Staging und Production**.
2. Eine eigene DB-Rolle statt eines separaten PostgreSQL-Schemas. Voraussetzung: Eigentum und Rechte sind wirklich getrennt (siehe unten).
3. Die App-Rolle ist **nicht** Eigentümer der Ledger-Tabellen. Sie hat **kein DDL, kein DELETE und kein TRUNCATE**.
4. `UPDATE` ist auf gültige finanzielle Übergänge beschränkt. Ein reines DELETE-Verbot gilt **nicht** als vollständiges Append-only.
5. Erhalten bleiben: `AIChatRequestGuard`/Idempotenz, `UNCERTAIN`, Provider-Reconciliation und Emergency Stop. Nach einem Dispatch gibt es keinen Retry.
6. Es werden keine neuen kostenpflichtigen Dienste oder Datenbanken angelegt. Ziel sind die **bestehenden** Datenbanken von Staging und Production.
7. Production-Chat bleibt geschlossen, bis die Bereitschaft geprüft und die Freigabe erteilt ist.

## Rechte- und Integritätsmodell (Schritt 2, als Migration)
| Rolle | Rechte auf `ai_ledger_*` |
|---|---|
| `vorneq_ledger_owner` (NOLOGIN) | Eigentümer. Nur für Migrationen, ausgeführt durch den Owner. |
| App-Rolle | `SELECT, INSERT, UPDATE`. Kein `DELETE`, `TRUNCATE` oder `REFERENCES`. Kein DDL, da die Rolle nicht Eigentümer ist. |

Trigger (`BEFORE UPDATE` / `BEFORE DELETE`) erzwingen in der Datenbank:
- **Reservierung:**
  - Identitäts- und Preisfelder sind unveränderlich: `id, account, environment, service_id, git_sha, actor_id, reserved_micro, created_at`.
  - Erlaubte Übergänge: `reserved → finalized`, `reserved → uncertain`, sowie `uncertain → finalized` nur mit einem `outcome` mit Präfix `reconciled:`.
  - `finalized` ist endgültig. `observed_micro ≥ 0` gilt nur beim Übergang nach `finalized`.
- **Konto:**
  - Nur die Beträge `reserved/finalized/uncertain` und `emergency_stop` sind veränderbar; alle Beträge bleiben ≥ 0.
  - `total_allowance_micro` ändert nur die Owner-Rolle.
- **DELETE** ist für alle Ledger-Tabellen verboten, auch für den Eigentümer. Ausnahme ist eine ausdrücklich gesetzte Owner-Session-Variable.

Das entspricht „Append-only für Fakten, kontrollierte Zustandsübergänge für Status“. Es ist kein vollständig unveränderliches Journal. Ein reines Event-Journal bleibt eine optionale spätere Verbesserung.

## Schritt 1 (PR #820): Abgleichsbericht
`ledger_reconciliation_report`:
- Eine einzige Transaktion `REPEATABLE READ, READ ONLY` (erste Anweisung). Isolation und Read-only-Modus werden ausgelesen und geprüft; ohne sie bricht der Bericht ab.
- **Je ein Digest für Staging und Production** über alle geldrelevanten Zeilen mit Identitätsfeldern (Actor, Service, SHA, Zeitstempel, Tokens, Outcome), dazu ein globaler Digest.
- **Erhaltung:** Die Summe der Aufteilung nach Umgebungen muss den Kontosummen entsprechen. Zeilen mit unbekannter Umgebung blockieren.
- Das **gemeinsame Allowance wird nur einmal berichtet und nie kopiert.** Jedes Ziel erhält ein neues, vom Owner festgelegtes Allowance. Die Summe beider Allowances darf das bisherige Gesamtlimit nicht überschreiten.
- Exit 0 nur, wenn kein Eintrag in `reserved`, `dispatched` oder `uncertain` offen ist und alle Tabellen vorhanden sind.

## Schritte 2–5
| Schritt | Inhalt | Live-Wirkung |
|---|---|---|
| 2 | `VORNEQ_AI_LEDGER_MODE=local` (Default `shared`): Ledger-Modelle auf `default`, Migration mit Rollen und Triggern, gemeinsamer Transaktionspfad für Guard und Reservierung | keine (Default aus) |
| 3 | `ledger_copy_to_local --environment X`: Voraussetzung ist ein `move_ready`-Bericht. Kopiert nur die Zeilen von X. Legt das Zielkonto mit Owner-Allowance an und übernimmt den bisherigen Verbrauch von X als `consumed_before_micro` mit Herkunftsvermerk. Vergleicht danach den Umgebungs-Digest von Quelle und Ziel. Bei Abweichung erfolgen Abbruch und Rollback der Zieltransaktion. | Owner-Freigabe |
| 4 | Staging auf `local`, Smoke-Test, Bericht auf der Ziel-DB | Owner-Freigabe |
| 5 | Production analog. Danach wird der gemeinsame Ledger **nur schreibgeschützt**. Löschung frühestens nach 30 Tagen und nur mit Freigabe | Owner-Freigabe |

Gesamtabgleich nach Schritt 5: Für jede Umgebung gilt Digest(Quelle, Umgebung) = Digest(Ziel). Außerdem gilt: Verbrauch(Staging-Ziel) + Verbrauch(Production-Ziel) = Verbrauch(gemeinsamer Ledger).

## Rollback (gilt auch nach neuen Buchungen)
Nur den Modus auf `shared` zurückzustellen **reicht nicht**, sobald im lokalen Ledger neue Buchungen entstanden sind. Ablauf:
1. Emergency Stop im lokalen Konto setzen. Danach entstehen keine neuen Reservierungen.
2. Offene `reserved`/`uncertain`-Einträge im lokalen Ledger mit dem Provider abgleichen und abschließen.
3. Bericht auf der lokalen DB erstellen. Neue Buchungen seit dem Cutover lassen sich über den Zeitstempel und das Fehlen in der Quelle eindeutig erkennen.
4. Deren Summe (`finalized` plus abgeglichenes `uncertain`) im gemeinsamen Ledger als `ExternalUsageRecord` mit Vermerk `rollback:<env>:<cutover-ts>` buchen und `consumed_before_micro` entsprechend erhöhen. Das geschieht in einer Transaktion mit vorherigem und nachfolgendem Bericht.
5. Erst dann den Modus auf `shared` stellen. Der lokale Ledger bleibt schreibgeschützt erhalten.

Der gemeinsame Ledger bleibt bis zum Abschluss von Schritt 5 und dem vollständigen Abgleich unverändert und erhalten.

## Kostenkontrolle über beide Umgebungen
- Allowance(Staging) + Allowance(Production) ≤ Gesamtlimit des Owners.
- Wenn möglich, gibt es pro Umgebung ein eigenes Provider-Projekt mit eigenem API-Key und eigenem Limit.
- Die interne Ledger-Grenze bleibt maßgeblich, weil Provider-Budgets teils nur warnen.
- Startwerte für das Staging-Budget: 50 Requests pro Tag, Reserve 100 000 µUSD, Tageslimit 5 000 000 µUSD.
