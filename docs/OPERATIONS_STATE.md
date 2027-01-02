# VORNEQ: Betriebsstand

**Stand: 25.12.2026, 17:50 Uhr (Berlin), Commit `49ef2953776714a19498c5ba87c41d51ffc470e7`.** Der Stand gilt nur für diesen Zeitpunkt. Vor einer Entscheidung neu prüfen: `/health/` beider Umgebungen und die letzten Läufe von `deploy.yml`.

Dieses Dokument ist keine Freigabe. Vorheriger Stand: `docs/audits/OPERATIONS_STATE_20261213.md`.

„Geprüft“ heißt: aus GitHub, dem Code oder der öffentlichen Website gelesen. „Gemeldet“ heißt: Angabe oder Bildschirmfoto des Eigentümers.

## Umgebungen

| | Staging | Production |
|---|---|---|
| Adresse | `vorneq-staging.onrender.com` | `samankherad-staging-v2.onrender.com` (historischer Name) |
| Commit | `49ef2953` | `49ef2953` |
| Deploy | Lauf 218, `STG-20261225-06` | Lauf 219, `PROD-20261225-06` |
| `/health/` | alle Prüfungen `ok` | alle Prüfungen `ok` |
| `schema_all_apps` | `ok` | `ok` |
| Datenbank laut `/health/` | `vorneq_staging_db_9i8v` | `vorneq_production_db` |

Alle Angaben geprüft. `/health/` ist eine Selbstauskunft der Anwendung und kein unabhängiger Nachweis der Datenbank (Issue #447). Lauf 220 ist eine zweite, korrekt abgelehnte Ausführung mit einer schon verbrauchten Freigabe.

Der Cron Job `vorneq-conversations-purge` führt täglich um 03:17 Uhr UTC `privacy_purge` aus. Er lief am 25.12.2026 um 17:04 Uhr mit Commit `49ef2953` ohne Fehler (gemeldet). Er wird **nicht** von `deploy.yml` aktualisiert: Nach Änderungen an der Löschung in Render unter „Builds“ neu bauen und die Zeile `PRIVACY_PURGE release=` prüfen.

`render.yaml` beschreibt diese Dienste nicht und darf nicht als Blueprint angewendet werden.

## Funktionen

| Funktion | Production | Grundlage |
|---|---|---|
| Öffentliche Seiten, Suche, Artikel | offen | geprüft |
| Registrierung | geschlossen | geprüft |
| KI-Chat für freigegebene Konten | antwortet | gemeldet |
| Tagesgrenze KI-Kosten | 1 USD insgesamt, 0,50 USD je Nutzer, sofern in Render nicht geändert | Code geprüft |
| Langzeitgedächtnis | aus | geprüft |
| Bilderzeugung | im Code gesperrt | geprüft |
| Sprache | nur Attrappe, in Production gesperrt | geprüft |
| Kontolöschung | Standard im Code: aus; Wert in Render nicht geprüft | Code geprüft |
| Impressum und Datenschutz | nicht veröffentlicht | geprüft |

## Prüfungen vor dem Merge

Regelsatz `VORNEQ-MAIN-PROTECTION-V1`: 13 Pflichtprüfungen, keine Ausnahmen, null vorgeschriebene Reviews. Eine unabhängige Prüfung findet derzeit nicht statt (SC_07).

## Offen

- **C02** und **SC_07** (kritisch), **GOV_BREACH_01**: kein Dokument schließt sie.
- **Bedeutung der Release-Gates:** `DEPLOY_GO=NO` steht weiter in älteren Dokumenten, während einzelne Deploys mit eigener Freigabe laufen. Der Eigentümer muss das klären.
- **Wiederherstellung** aus einer echten Sicherung ist nicht nachgewiesen. Der CI-Test nutzt künstliche Daten.
- **Pillow** (CVE-2026-137940): im Code seit 2027-01-02 mit Version 13.1.0 behoben, die Ausnahme in der Prüfung ist entfernt. Die drei mittleren Dependabot-Meldungen betrafen nur diesen Fehler. In Staging und Production wirkt es erst nach einem Deploy.

## Unbekannt

Kontostand und offene Reservierungen des Ledgers, aktives KI-Modell, Speicherort hochgeladener Dateien (`USE_OBJECT_STORAGE`), Schema der Ledger-Datenbank, Aufbewahrung der Render-Protokolle.
