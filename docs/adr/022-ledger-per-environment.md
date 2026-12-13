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

## Rechte- und Integritätsmodell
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

## Umgesetzt in PR #820 (Default bleibt `shared`, keine Live-Wirkung)
| Baustein | Umsetzung |
|---|---|
| Modus | `VORNEQ_AI_LEDGER_MODE=shared\|local`. Ungültige Werte verhindern den Start. Im Modus `local` laufen Ledger-Modelle und Migrationen auf `default`. Die alte gemeinsame DB wird nie migriert und dient nur noch als Kopierquelle. |
| Eine Transaktion | Mit `reserve(..., on_reserved=…)` entstehen Reservierungszeile und Job-Bindung `LEDGER_RESERVED` in **derselben** Transaktion. Schlägt die Bindung fehl (z. B. bei verlorener Lease), wird die Reservierung zurückgerollt. Im Modus `shared` ist der Hook verboten. `AIChatRequestGuard` wird bewusst **vorher** committed: Er ist der Idempotenz-Anker und darf bei einem Rollback der Reservierung nicht verschwinden. |
| Rechte | `ledger_install_guards`, ausgeführt vom Owner, idempotent, mit Dry-Run. Eigentümer der Tabellen ist `vorneq_ledger_owner` (NOLOGIN). Die App-Rolle erhält nur `SELECT, INSERT, UPDATE`. Ist die App-Rolle Mitglied der Owner-Rolle, bricht der Befehl ab. |
| UPDATE-Grenzen | Trigger. Reservierung: Identitäts- und Betragsfelder sind unveränderlich. Erlaubt sind nur `reserved→finalized\|uncertain` und `uncertain→finalized` mit `reconciled:`; `finalized` ist endgültig. Konto: Konfigurationsfelder darf nur die Owner-Rolle ändern. `ExternalUsageRecord` ist insert-only. |
| DELETE/TRUNCATE | Werden per Trigger abgelehnt. Ausnahme nur, wenn **beide** Bedingungen gelten: Session-Variable `vorneq.ledger_maintenance=on` **und** `session_user` ist Mitglied der Owner-Rolle. Die App-Rolle ist kein Mitglied und kann die Ausnahme daher nicht aktivieren. |
| Abgleichsbericht | Fehlende Pflichttabellen werden gemeldet, **bevor** sie abgefragt werden. `ExternalUsageRecord` (id, Konto, Betrag, Vermerk, Zeit) fließt in den globalen Digest ein. Unbekannte Umgebungen blockieren den Umzug, auch bei `ProviderBoundReservation`. Es gibt Digests pro Umgebung und pro Konto, ohne Konto-ID, damit Quelle und Ziel vergleichbar sind. |
| Kopieren | `ledger_copy_to_local`, nach dem Prinzip Dry-Run → `--confirm`. **Schreibstopp der Umgebung an der Quelle:** Die Umgebung ist aus `allowed_environments` des Quellkontos entfernt, sodass `reserve` dort abgelehnt wird. Gelesen wird aus einem Snapshot der Quelle. Das Ziel wird in einer Transaktion geschrieben. Vor dem Commit muss Digest(Ziel) = Digest(Quelle) gelten, und ein erneutes Lesen der Quelle muss unverändert sein; sonst folgt ein Rollback. |
| Keine Doppelzählung | Die kopierte Historie zählt genau einmal, nämlich in `finalized_micro`. `consumed_before_micro` des Zielkontos ist 0. Das Allowance setzt der Owner neu; es muss ≥ Historie sein. Das Zielkonto startet mit `emergency_stop=True`. |
| Rollback | `ledger_rollback_to_shared`. Voraussetzungen: lokaler Emergency Stop gesetzt, keine offenen Zeilen. Nur Buchungen, die es lokal gibt, aber nicht in der Quelle, werden als **eine** `ExternalUsageRecord` mit Vermerk `rollback:<env>:<cutover-id>` gebucht, und `consumed_before_micro` steigt um denselben Betrag. **Idempotent:** Der Vermerk ist eindeutig (Unique-Index plus Prüfung unter Kontosperre). Eine Wiederholung bucht nichts; abweichende Beträge führen zu HOLD. Erst danach wird der Modus auf `shared` zurückgestellt. |

### Nachtrag (Owner-Review 2026-12-07)
| Punkt | Entscheidung im Code |
|---|---|
| `ProviderBoundReservation` / `ProviderBudgetAccount` | Getrenntes, ausschließlich für Tests freigegebenes Ledger (`_fixture_guard`). **Existiert in der Quelle oder lokal auch nur eine Zeile, gilt HOLD** für Kopieren und Rollback. Ein Migrationspfad wird erst gebaut, wenn es produktiv genutzt wird. |
| `ExternalUsageRecord` | Bestehende Einträge sind Verbrauch vor dem Cutover und stecken schon in `consumed_before_micro` der Quelle. Sie werden **nicht kopiert**, aber im Gesamtdeckel berücksichtigt. Lokal nach dem Cutover gebuchte Einträge fließen in den Rollback ein. |
| Rollen und Trigger atomar | `ledger_install_guards` führt alle Anweisungen in **einer** Transaktion aus und prüft danach Trigger, Eigentümer, DELETE/TRUNCATE-Rechte und Rollenmitgliedschaft. Bei einem Fehler oder einer fehlgeschlagenen Prüfung wird alles zurückgerollt. |
| Rollback aller Kostenarten | Text-Reservierungen (`observed`), `ProductionImageUsage` (`observed`, sonst konservativ `estimated`) und lokale `ExternalUsageRecord`. Offene Text- oder Bildzeilen und Provider-bound-Zeilen führen zu HOLD. |
| Gesamtdeckel bei stufenweiser Übertragung | Jede Kopie legt in der Quelle eine `allocation:<env>:<ziel-id>`-Markierung an. Das ist **kein** Verbrauch, `consumed_before_micro` bleibt unverändert. Es gilt Σ Zuteilungen ≤ `total_allowance − safety_reserve − consumed_before` der Quelle, geprüft unter Kontosperre. Die Markierung ist eindeutig (Unique-Index) und idempotent: Nach einem Fehler beim Ziel wird sie bei der Wiederholung wiederverwendet. Eine abweichende Zuteilung für dieselbe Umgebung führt zu HOLD. Der Bericht weist Zuteilungen getrennt vom Verbrauch aus. |

Bekannte Grenze: Der bezahlte Image-Worker nutzt in seinem Preflight weiterhin ausdrücklich die gemeinsame Ledger-DB. Bezahlte Bildverarbeitung bleibt aus und wird erst in einem eigenen Schritt umgestellt.

## Ablauf beim Live-Umzug (jeweils mit Owner-Freigabe)
1. Bericht auf der gemeinsamen DB: `move_ready: true`. Offene Einträge vorher mit dem Provider abgleichen.
2. Backup der Ziel-DB, Restore einmal testen. Migrationen von `ai_ledger` im Modus `local` auf die Ziel-DB anwenden.
3. `ledger_install_guards --app-role <app>`, ausgeführt als Owner.
4. Umgebung X aus `allowed_environments` der Quelle entfernen (Schreibstopp). Dann `ledger_copy_to_local` zuerst als Dry-Run, danach mit `--confirm`.
5. Service X auf `VORNEQ_AI_LEDGER_MODE=local` umstellen. Smoke-Test. Emergency Stop des Zielkontos lösen.
6. Danach Production analog. Der gemeinsame Ledger bleibt schreibgeschützt erhalten. Löschung frühestens nach 30 Tagen und nur mit Freigabe.

## Kostenkontrolle über beide Umgebungen
- Allowance(Staging) + Allowance(Production) ≤ Gesamtlimit des Owners.
- Wenn möglich, gibt es pro Umgebung ein eigenes Provider-Projekt mit eigenem API-Key und eigenem Limit.
- Die interne Ledger-Grenze bleibt maßgeblich, weil Provider-Budgets teils nur warnen.
- Startwerte für das Staging-Budget: 50 Requests pro Tag, Reserve 100 000 µUSD, Tageslimit 5 000 000 µUSD.

## Recovery-28 — zusätzliche Fail-Closed-Kontrollen (LAB, keine Live-Freigabe)
- Der aktuelle Cap, Schreibstopp, offene Kontobeträge und eindeutige Zuteilung pro Umgebung werden unter derselben Quellkontosperre erneut geprüft. Ein Retry mit abweichender Zuteilung ist HOLD.
- Nach einer Zuteilung sind neue Reservierungen auf dem gemeinsamen Quellkonto gesperrt. Die andere Umgebung kann während des Cutovers nicht weiter aus dem gemeinsamen Konto reservieren. Dies ersetzt die frühere Annahme eines parallel nutzbaren gemeinsamen Kontos.
- Rollback verwendet `rollback:<env>:<local-ledger-uuid>` als stabile Identität; `--cutover-id` ist nur ein Label. Abweichende historische Marker oder fehlende passende Zuteilung führen zu HOLD. Keine automatische Aufhebung des Quellkontostopps.
- Keine Behauptung einer verteilten atomaren Transaktion, eines produktiv qualifizierten Cutovers oder einer Freigabe zur bezahlten Verarbeitung. Crash-Recovery und unabhängige Finanzautorität bleiben separat zu qualifizieren.

- Noch nicht übertragene FINALIZED-Textkosten werden zusätzlich zu den Zuteilungen auf den gemeinsamen Cap angerechnet (auch bei Dry-Run); ungültige oder mehrfache Zuteilungsmarker blockieren die Aufnahme. Der bereits bestehende separate, ungekappte Bildkostenpfad ist nicht freigegeben.
