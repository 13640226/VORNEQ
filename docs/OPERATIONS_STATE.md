# VORNEQ: Betriebsstand

**Stand: 02.01.2027, 14:46 Uhr (Berlin), Commit `7d1ac93788f27af7c3ef03a5edaed59f1f5853a5`.** Der Stand gilt nur für diesen Zeitpunkt. Vor einer Entscheidung neu prüfen: `/health/` beider Umgebungen und die letzten Läufe von `deploy.yml`.

Dieses Dokument ist keine Freigabe. Frühere Stände: der vom 25.12.2026 im Git-Verlauf dieser Datei, der vom 13.12.2026 in `docs/audits/OPERATIONS_STATE_20261213.md`.

„Geprüft“ heißt: aus GitHub, dem Code oder der öffentlichen Website gelesen. „Gemeldet“ heißt: Angabe oder Bildschirmfoto des Eigentümers.

## Umgebungen

| | Staging | Production |
|---|---|---|
| Adresse | `vorneq-staging.onrender.com` | `samankherad-staging-v2.onrender.com` (historischer Name) |
| Commit | `7d1ac937` | `7d1ac937` |
| Deploy | Lauf 225, `STG-20270102-02` | Lauf 226, `PROD-20270102-02` |
| `/health/` | alle Prüfungen `ok` | Commit und Smoke-Test vom Deploy-Lauf bestätigt, Einzelwerte nicht erneut gelesen |
| `schema_all_apps` | `ok` | `ok` mit `f1486ae7` am selben Tag (gemeldet); seitdem keine Migration |
| `VORNEQ_RESEARCH_ENABLED` | ein, seit 02.01.2027, nur mit Testdaten | soll aus sein (Standard: aus); nach dem Deploy noch nicht geprüft |
| Datenbank laut `/health/` | `vorneq_staging_db_9i8v` | `vorneq_production_db` |

Angaben geprüft, soweit nicht anders vermerkt. `/health/` ist eine Selbstauskunft der Anwendung und kein unabhängiger Nachweis der Datenbank (Issue #447).

Der Cron Job `vorneq-conversations-purge` führt täglich um 03:17 Uhr UTC `privacy_purge` aus. Seit dem 02.01.2027 ist er mit Commit `7d1ac937` gebaut; der letzte erfolgreiche Lauf war am selben Tag um 10:23 Uhr, also vor diesem Build (beides gemeldet). Er wird **nicht** von `deploy.yml` aktualisiert: Nach Änderungen an der Löschung in Render unter „Deploys“ mit „Manual Build“ neu bauen, nicht mit „Trigger Run“ (löscht sofort), und nach dem nächsten Lauf die Zeile `PRIVACY_PURGE release=` prüfen.

`render.yaml` beschreibt diese Dienste nicht und darf nicht als Blueprint angewendet werden.

## Funktionen

Stand 25.12.2026, seitdem nicht erneut geprüft, außer der Zeile zu Research.

| Funktion | Production | Grundlage |
|---|---|---|
| Öffentliche Seiten, Suche, Artikel | offen | geprüft |
| Registrierung | geschlossen | geprüft |
| KI-Chat für freigegebene Konten | antwortet | gemeldet |
| Tagesgrenze KI-Kosten | 1 USD insgesamt, 0,50 USD je Nutzer, sofern in Render nicht geändert | Code geprüft |
| Langzeitgedächtnis | aus | geprüft |
| Bilderzeugung | im Code gesperrt | geprüft |
| Sprache | nur Attrappe, in Production gesperrt | geprüft |
| Research (Projekte, Seiten, Export) | im Code vorhanden, Schalter standardmäßig aus | Code geprüft |
| Kontolöschung | Standard im Code: aus; Wert in Render nicht geprüft | Code geprüft |
| Impressum und Datenschutz | nicht veröffentlicht | geprüft |

## Prüfungen vor dem Merge

Regelsatz `VORNEQ-MAIN-PROTECTION-V1`: 13 Pflichtprüfungen, keine Ausnahmen, null vorgeschriebene Reviews. Eine unabhängige Prüfung findet derzeit nicht statt (SC_07).

## Offen

- **C02** und **SC_07** (kritisch), **GOV_BREACH_01**: kein Dokument schließt sie.
- **Bedeutung der Release-Gates:** `DEPLOY_GO=NO` steht weiter in älteren Dokumenten, während einzelne Deploys mit eigener Freigabe laufen. Der Eigentümer muss das klären.
- **Wiederherstellung** aus einer echten Sicherung ist nicht nachgewiesen. Der CI-Test nutzt künstliche Daten.
- **Pillow** (CVE-2026-137940): seit 2027-01-02 mit Version 13.1.0 behoben und mit den Deploys vom selben Tag in den Webdiensten von Staging und Production, außerdem im Build des Cron Jobs. Der Image Worker wurde dabei nicht aktualisiert; er steht auf HOLD und hat einen eigenen Freigabeweg (`docs/operations/WORKER_R3_RELEASE_TIERS.md`).
- **Research in Production einschalten:** eigene Entscheidung des Eigentümers, nach der Erprobung auf Staging.

## Unbekannt

Kontostand und offene Reservierungen des Ledgers, aktives KI-Modell, Speicherort hochgeladener Dateien (`USE_OBJECT_STORAGE`), Schema der Ledger-Datenbank, Aufbewahrung der Render-Protokolle.
