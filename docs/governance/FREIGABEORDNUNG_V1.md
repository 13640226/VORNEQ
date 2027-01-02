# Freigabeordnung V1

| Feld | Wert |
|---|---|
| Kennung | `OWNER-DEC-FREIGABEORDNUNG-20270102-01` |
| Eigentümer | Hamid Reza Asadian Dehaghani, GitHub-Konto `13640226` |
| Grundlage | geprüfter Stand `main` @ `ab6fdb4fdb60fbd10461773e4d6ad8c320e934f3` |
| Verfasser | KI im Auftrag des Eigentümers; keine unabhängige Prüfung |

**Gültigkeit:** Diese Ordnung gilt ab dem Merge nach `main`, aber nur, wenn der Eigentümer vorher im PR eine Entscheidung mit der oben genannten Kennung und der Blob-Kennung dieser Datei veröffentlicht hat. Der Merge allein genügt nicht. Sie gilt nur für die Zukunft.

Sie hebt keinen HOLD auf, schließt keinen Befund, ändert keine technische Sperre und erlaubt selbst keine Handlung.

## 1. Regeln

**Regel 1: HOLD, Freigabe und Qualifikation sind drei verschiedene Dinge.**

| Begriff | Frage | Beispiel |
|---|---|---|
| HOLD oder `NO` | Gibt es eine Dauererlaubnis? | `DEPLOY_GO=NO`: nein |
| Freigabe | Darf genau diese eine Handlung geschehen? | `OWNER-AUTH-DEPLOY … @ <SHA>` |
| Qualifikation | Ist das Verfahren belegt sicher? | `OPERATIONAL_QUALIFICATION=NOT_QUALIFIED` |

Keines folgt aus einem anderen.

**Regel 2: Eine Freigabe ist eine begrenzte Ausnahme vom HOLD.** Sie nennt Handlung, Ziel, SHA, Umfang, Rückweg, Kosten und was nicht erlaubt ist. Sie gilt für einen Versuch. Danach ist sie verbraucht, auch wenn der Versuch scheitert. Der HOLD steht unverändert. Ausnahme: Ein Befehl, den das Runbook für einen Abbruch ausdrücklich zur Wiederholung vorsieht, gehört zum selben Versuch.

**Regel 3: Ein nicht qualifiziertes Verfahren darf nur einzeln benutzt werden** und nie als sicher belegt bezeichnet werden.

**Regel 4: Freigaben wandern nicht.** Merge erlaubt keinen Deploy. Deploy erlaubt keine Migration. Staging erlaubt nicht Production. Ein anderer SHA, eine andere Umgebung oder Datenbank braucht eine neue Freigabe. Mehrere Handlungen dürfen in einem Kommentar stehen, wenn jede einzeln genannt ist.

**Regel 5: Manche HOLDs öffnet keine Einzelfreigabe.** Echte Zahlungen, Auszahlungen, echter Handel, bezahlte KI-Anbieter und der öffentliche Start brauchen zuerst eine eigene Entscheidung, die den HOLD mit Umfang und Bedingungen ändert.

**Regel 6: Freigaben stehen schriftlich auf GitHub,** als Kommentar des Kontos `13640226`, vor der Handlung. Ein „Ja“ im Chat erlaubt einer KI die Vorbereitung und die dort konkret genannte Handlung. Es ersetzt keinen Kommentar, den Abschnitt 2 verlangt. Kommentare anderer Konten zählen nicht.

**Regel 7: Rangfolge bei Widerspruch.**
1. Gesetz und Vertrag.
2. Technische Sperren. Sie werden geändert, nicht umgangen.
3. Die jüngste ausdrückliche Entscheidung des Eigentümers mit Kennung, in ihrem Umfang.
4. ADR-021 und andere angenommene Regeln.
5. Runbooks.
6. Statuszeilen, Berichte und Vorschläge, auch von KI. Sie ändern keine Regel.

Bleibt es unklar, gilt für genau diese Handlung die strengere Lesart.

**Regel 8: Statuszeilen gelten für ihren Zeitpunkt.** Den aktuellen Stand führt nur `docs/OPERATIONS_STATE.md`. Alte Dokumente werden nicht umgeschrieben.

**Regel 9: Widerruf und Stopp.** Ein Widerruf gilt sofort für alles, was noch nicht begonnen hat. Ändert sich SHA oder Umfang, ist das Ziel unbekannt oder schlägt eine Prüfung fehl, stoppt die betroffene Handlung, nicht das ganze Projekt.

## 2. Welche Handlung braucht was?

Klasse nach ADR-021. „Gebündelte Freigabe“: ein Kommentar mit allen Angaben aus Regel 2.

| Handlung | Klasse | Schriftliche Freigabe | Technisch erzwungen? | Wer führt aus |
|---|---|---|---|---|
| Lesen, lokale Arbeit | niedrig | keine; Auftrag genügt | nein | Eigentümer oder KI |
| Push auf einen Branch, Draft-PR, Ready | niedrig | keine; Auftrag im Chat mit SHA | `main` ist geschützt | KI im Auftrag |
| Merge, niedrig oder mittel | nach Inhalt | `OWNER-AUTH-MERGE` im PR | **ja** | Eigentümer, oder KI nach Abschnitt 3.5 |
| Merge, hoch | hoch | gebündelte Freigabe und `OWNER-AUTH-MERGE` im PR | nur die zweite | wie oben |
| Deploy Staging | mittel | `OWNER-AUTH-DEPLOY … staging` in #448 | **ja**, im Workflow | **nur Eigentümer** |
| Deploy Production | hoch | gebündelte Freigabe und `OWNER-AUTH-DEPLOY … production` in #448 | nur die zweite, dazu Staging zuvor | **nur Eigentümer** |
| Notfall-Rollback | hoch | nach Abschnitt 3.2 | nein; wird nur erkannt | **nur Eigentümer** |
| Migration Staging | mittel | Kommentar in #448: SHA, Datenbank, Namen der Migrationen | **nein** | **nur Eigentümer**, Render Shell |
| Migration Production | hoch | gebündelte Freigabe in #448: SHA, Datenbank, Namen | **nein**; die Befehle im Runbook prüfen SHA, Datenbank und Plan | **nur Eigentümer**, Render Shell |
| Andere schreibende Shell-Befehle | Production hoch, sonst mittel | Kommentar in #448 je Befehl | nein | **nur Eigentümer** |
| Cron Job neu bauen | mittel | Kommentar in #448 mit SHA; darf in der Deploy-Freigabe stehen | nein | **nur Eigentümer** |
| Schalter in Render | Production hoch, sonst mittel | Kommentar in #448: Variable, Wert, Dienst, Rückweg; keine Geheimnisse | nein | **nur Eigentümer** |
| Geheimnisse, Rollen, Ruleset | hoch | gebündelte Freigabe, ohne den Wert | teilweise | **nur Eigentümer** |
| Nutzerdaten von Hand löschen oder exportieren | hoch | gebündelte Freigabe | teilweise | **nur Eigentümer** |
| Image Worker | hoch | `docs/operations/WORKER_R3_RELEASE_TIERS.md` | teilweise | HOLD |
| Bezahlte KI, Zahlung, Auszahlung, echter Handel, öffentlicher Start | hoch | zuerst Entscheidung nach Regel 5 | teilweise | HOLD |

Für reine Lesebefehle in der Shell ändert diese Ordnung nichts. Es gelten weiter das Runbook und `OWNER-DEC-STAGING-MIGRATE-01` in Issue #448. Kein Befehl darf personenbezogene Daten oder Geheimnisse ausgeben.

Diese Tabelle ergänzt ADR-021 um Staging, Migrationen auf Staging, Cron Job und Schalter. Die Anforderungen von ADR-021 bleiben vollständig bestehen.

## 3. Einzelne Festlegungen

### 3.1 Migrationen

Der Weg für Migrationen ist die Render Shell nach `docs/runbooks/production-migrations-shell.md`, auch in Production und obwohl C02 offen ist. Jede Migration braucht ihre eigene Freigabe vor der Ausführung, den Preflight und die Anwendung mit Namen. Das schließt C02 nicht und öffnet keine Dauererlaubnis: `MIGRATION_GO=NO` und `DATABASE_GO=NO` bleiben. Die deaktivierten Migrations-Workflows bleiben deaktiviert.

Insoweit ersetzt dies die Aussage zu Production in `OWNER-DEC-DEPLOY-PATH-01`, Punkt 5, und in `OWNER-DEC-G4-OPEN-01`, für genau benannte Einzelmigrationen.

### 3.2 Notfall-Rollback

Ein Deploy über das Render-Dashboard ist nur erlaubt, wenn **alle** Bedingungen erfüllt sind:
- Production oder Staging ist gestört, und der Workflow „Deploy“ kann den Rückweg nicht ausführen.
- Das Ziel ist ein Commit aus `main`, der in dieser Umgebung schon fehlerfrei lief, und passt zur vorhandenen Datenbank.
- Vorher steht ein Kommentar in #448: Umgebung, SHA, Störung, Grund.
- Danach folgt ein Bericht in #448 mit Zeit und Ergebnis.

Ist GitHub selbst nicht erreichbar, hält der Eigentümer diese Angaben vorher mit Uhrzeit fest und trägt den Kommentar nach. Jeder andere Dashboard-Deploy bleibt eine Abweichung.

### 3.3 C02

Das Restrisiko wurde am 2026-11-17 für den damaligen Umfang angenommen ([Issue #407](https://github.com/13640226/VORNEQ/issues/407#issuecomment-6933228149)). Für alles danach bleibt `C02=OPEN_CRITICAL`. Die Annahme von damals ist keine Freigabe für neue Migrationen.

### 3.4 Unabhängige Prüfung

Für gewöhnliche Entwicklung, Merges und Deploys ist keine unabhängige menschliche Prüfung vorgeschrieben. Erlassen ist diese Pflicht, nicht der Befund: `SC_07=OPEN_CRITICAL`.

**Neue Bedingung:** Eine externe menschliche Sicherheitsprüfung mit schriftlichem Auftrag ist nötig, bevor
- die ersten echten Zahlungen oder Auszahlungen laufen,
- die Registrierung für alle geöffnet wird oder
- echter Handel möglich wird.

Eine Prüfung durch KI oder durch ein Konto des Eigentümers zählt dafür nicht. SC_07 schließt erst nach den Bedingungen aus SC_07 V1.6, Abschnitt 5.

### 3.5 Ausführung eines Merges durch eine KI

Erlaubt, wenn der Eigentümer es für genau diesen PR und SHA beauftragt hat, alle verlangten Kommentare stehen, die Pflichtprüfungen grün sind und `main` sich nicht bewegt hat. Der Befehl bindet den SHA. `--admin`, Auto-Merge und jede Umgehung sind verboten. Deploys startet eine KI nie.

## 4. Überholte Stellen

| Stelle | Jetzt |
|---|---|
| `*_GO=NO` neben einzelnen Freigaben | Regeln 1 und 2 |
| `OWNER_DEC_REVIEWER_REMOVAL_01.md`: `SC_07 = WAIVED_BY_OWNER` | Abschnitt 3.4 |
| `HARD_STOP=ACTIVE` und `STOP_340=ACTIVE` in älteren Listen | Regel 8. Für gewöhnliche Entwicklung kein Hindernis; die Originalquelle bleibt nicht wiederhergestellt |
| Issue #448, ursprüngliche Regel 1 (nur Dashboard) | `deploy.yml`, Ausnahme nur nach Abschnitt 3.2 |
| `OWNER_DIRECT_MERGE_POLICY_V1`, §3: kein Schutz für `main` | Zustandsangabe von damals. Ruleset 28308775 ist aktiv |
| ADR-021, Tabelle: Migration über GitHub-Workflows | Abschnitt 3.1 |

**Weiter offen:** Umfang und Aufhebungsbedingung von `LIVE_RELEASE_HOLD` und `FINANCIAL_OPERATIONAL_HOLD` (eigenes Dokument); maßgeblicher Name der Merge-Pflichtprüfung (Issue #932); Zukunft von PR #963 und #968; `C02`, `SC_07`, `GOV_BREACH_01`.

Nur Vorschläge ohne Geltung bleiben `DEPLOYMENT_AUTHORITY_R5_*`, `CONDITIONAL_AUTHORIZATION_ACTIVATION_REVOCATION_V1_2026-12-28.md` und die PR943-Kandidaten.

## 5. Vorlagen

Gebündelte Freigabe, zum Beispiel für einen Production-Deploy mit Migration:

```
Eigentümer-Freigabe nach ADR-021 (Risikoklasse hoch): Production, Commit <SHA>.
Umfang: <Deploy / Preflight / Migrationen mit Namen / Cron Job> auf <Dienst, Datenbank>.
Rückweg: <SHA oder Schritt>. Kosten: <keine oder Betrag>.
Nicht freigegeben: <…>.
```

Migration auf Staging:

```
Eigentümer-Freigabe: Migration <app.name> auf Staging, Datenbank <Name>, Commit <SHA>. Rückweg: <…>. Kosten: keine.
```

Die Zeilen `OWNER-AUTH-MERGE` und `OWNER-AUTH-DEPLOY` stehen immer allein in einem eigenen Kommentar und werden nie bearbeitet.

## 6. Probe auf Papier

| Fall | Ergebnis nach dieser Ordnung |
|---|---|
| Dokumenten-PR mit gültigem `OWNER-AUTH-MERGE`, danach neuer Commit | nicht erlaubt; neuer SHA, neue Freigabe (Regel 4) |
| Production-Deploy nur mit der Zeile `OWNER-AUTH-DEPLOY` | technisch möglich, aber unvollständig; gebündelte Freigabe fehlt (Abschnitt 2) |
| Migration in Production nach „Ja“ im Chat | nicht erlaubt; Kommentar in #448 fehlt (Regel 6) |
| Migration bricht wegen einer Sperre ab, Runbook sieht Wiederholung vor | derselbe Versuch (Regel 2) |

## 7. Unveränderte Statuswerte

`LIVE_RELEASE_HOLD=PRESERVED` · `FINANCIAL_OPERATIONAL_HOLD=PRESERVED` · `ARCHITECTURE_FREEZE=HOLD` · `RELEASE_GATE=NO_GO` · `LAB_AUTHORIZATION=NOT_GRANTED` · `MERGE_AUTHORIZATION=NOT_QUALIFIED` · `MERGE_GO=NO` · `DEPLOY_GO=NO` · `DATABASE_GO=NO` · `MIGRATION_GO=NO` · `REAL_PAYMENT_GO=NO` · `REAL_PAYOUT_GO=NO` · `REAL_TRADING_GO=NO` · `PAID_PROVIDER_GO=NO` · `COMMERCIAL_LAUNCH_APPROVED=NO` · `OPERATIONAL_QUALIFICATION=NOT_QUALIFIED` · `C02=OPEN_CRITICAL` · `SC_07=OPEN_CRITICAL` · `GOV_BREACH_01=OPEN`
