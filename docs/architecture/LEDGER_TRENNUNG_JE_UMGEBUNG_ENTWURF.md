# Ledger-Trennung je Umgebung — Befund und Entwurf

Stand: 2026-12-30, geprüft gegen `main` `5af944c0`; `apps/ai_ledger` ist seitdem unverändert. Nur Entwurf: kein Code, keine Migration,
keine Änderung an Render. Setzt die Eigentümer-Entscheidung aus ADR-022 um.

## 1. Befund

Geprüft mit künstlichen Konten auf einer Wegwerf-PostgreSQL 16, ohne Provider.

| Fall | Ergebnis heute |
|---|---|
| Ein Konto für beide Umgebungen: Staging reserviert das Guthaben | Production wird danach abgelehnt. Staging kann also das Production-Budget aufbrauchen |
| Zwei Konten, jedes nur für eine Umgebung | Fremde Nutzung wird in beide Richtungen abgelehnt; ein leeres Staging-Konto lässt Production unberührt |
| Unbekannte Umgebung | abgelehnt |
| Zweite Abrechnung derselben Reservierung | abgelehnt, Betrag unverändert |
| Abrechnung einer Production-Reservierung aus einem Staging-Prozess | **möglich**; `settle()` und `release()` prüfen die Umgebung nicht |
| Monatsgrenze | gibt es nicht |

`BudgetAccount.allowed_environments` steht im Datenmodell auf `staging,production`.
Ob das echte Konto so eingestellt ist, wurde nicht geprüft; dafür fehlt der Zugriff.

## 2. Folgerung

Die Budgets lassen sich ohne neue Tabelle und ohne neue Datenbank trennen: ein
Konto je Umgebung, `VORNEQ_AI_LEDGER_ID` je Dienst verschieden. Das ist weniger als
das Ziel aus ADR-022. Beide Dienste hätten weiter Zugang zu derselben Ledger-Datenbank;
ein übernommener Staging-Dienst könnte Production-Zeilen lesen oder ändern.

| Stufe | trennt | braucht | schützt vor |
|---|---|---|---|
| 1 Konten | Guthaben, Tages- und Monatsgrenze, Notstopp | kleine Code-Änderung; zwei Konten; je Dienst eine ID | Fehlbedienung, Fehler, Lasttest auf Staging |
| 2 Rollen | Rechte je Datenbank-Login | getrennte Logins mit eingeschränkten Zeilen | Zugriff mit den Zugangsdaten der anderen Umgebung |
| 3 Datenbanken (ADR-022, Ziel) | alles | qualifizierter Umzug; heute gesperrt | gemeinsamen Ausfall und gemeinsame Verwaltung |

Vorschlag: Stufe 1 jetzt umsetzen, Stufe 2 vor der ersten bezahlten Staging-Anfrage,
Stufe 3 nach dem in ADR-022 verlangten Nachweis.

## 3. Änderung für Stufe 1

1. `reserve_with_config` verlangt `account.allowed_environments == environment`. Ein Konto für zwei Umgebungen wird abgelehnt.
2. `settle` und `release` vergleichen die gespeicherte Umgebung mit der laufenden und verändern bei Abweichung nichts.
3. Monatsgrenze in derselben gesperrten Transaktion wie die Tagesgrenze, je Umgebung und je Nutzer. Fehlender oder ungültiger Wert: Ablehnung.
4. Neue Konten ohne ausdrückliche Umgebung werden vom Verwaltungsbefehl abgelehnt.

**Reihenfolge beim Einführen.** Punkt 1 lehnt auf einem gemeinsamen Konto jede neue
Anfrage ab, auch in Production. Deshalb zuerst Notstopp setzen, offene Reservierungen
abstimmen, zwei Konten anlegen und IDs setzen, dann erst den neuen Stand ausrollen.
Rückweg: vorheriger Stand; die beiden Konten bleiben gültig.

## 4. Abnahme

| Test | heute | nach Stufe 1 |
|---|---|---|
| STAGING_CANNOT_CHARGE_PRODUCTION | nur mit getrennten Konten | immer |
| PRODUCTION_CANNOT_CHARGE_STAGING | nur mit getrennten Konten | immer |
| FOREIGN_SETTLEMENT = DENY | nein | ja |
| UNKNOWN_ENVIRONMENT = DENY | ja | ja |
| MISSING_BUDGET = DENY | Tagesgrenze ja | auch Monatsgrenze |
| CAP_EXCEEDED = DENY | Tagesgrenze ja | auch Monatsgrenze, auch bei gleichzeitigen Anfragen |
| DUPLICATE_SETTLEMENT = DENY | ja | ja |

Alle Tests laufen gegen PostgreSQL mit echten Zeilensperren.

## 5. Entscheidungen des Eigentümers

1. Stufe 1 als Code umsetzen (Draft-PR, kein Deploy).
2. Höhe der Monatsgrenzen für Production gesamt, je Nutzer und Staging.
3. Später getrennt: Konten anlegen und IDs in Render setzen.
