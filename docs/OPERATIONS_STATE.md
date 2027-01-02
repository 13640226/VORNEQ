# VORNEQ: Betriebsstand

**Stand: 02.01.2027, 16:39 Uhr (Berlin), Commit `80ce35ed9823cb2761c383051882e1ef17735411`.** Der Stand gilt nur für diesen Zeitpunkt. Vor einer Entscheidung neu prüfen: `/health/` beider Umgebungen und die letzten Läufe von `deploy.yml`.

Dieses Dokument ist keine Freigabe. Frühere Stände: der vom 25.12.2026 im Git-Verlauf dieser Datei, der vom 13.12.2026 in `docs/audits/OPERATIONS_STATE_20261213.md`.

„Geprüft“ heißt: aus GitHub, dem Code oder der öffentlichen Website gelesen. „Gemeldet“ heißt: Angabe oder Bildschirmfoto des Eigentümers.

## Umgebungen

| | Staging | Production |
|---|---|---|
| Adresse | `vorneq-staging.onrender.com` | `samankherad-staging-v2.onrender.com` (historischer Name) |
| Commit | `80ce35ed` | `80ce35ed` |
| Deploy | Lauf 227, `STG-20270102-03` | Lauf 229, `PROD-20270102-03` |
| Migrationen `marketplace 0003`, `core 0012` | angewendet (gemeldet) | angewendet (gemeldet) |
| `/health/` | Commit und Smoke-Test vom Deploy-Lauf bestätigt, Einzelwerte nicht erneut gelesen | Commit und Smoke-Test vom Deploy-Lauf bestätigt, Einzelwerte nicht erneut gelesen |
| `schema_all_apps` | nach der Migration nicht erneut gelesen | nach der Migration nicht erneut gelesen |
| Hochgeladene Dateien | auf dem Server (`FileSystemStorage`); ob ein Disk dahinter liegt, ist nicht geprüft | Objektspeicher (`S3Storage`); beides gemeldet |
| `VORNEQ_RESEARCH_ENABLED` | ein, seit 02.01.2027, nur mit Testdaten | soll aus sein (Standard: aus); nach dem Deploy noch nicht geprüft |
| Datenbank laut `/health/` | `vorneq_staging_db_9i8v` | `vorneq_production_db` |

Angaben geprüft, soweit nicht anders vermerkt. `/health/` ist eine Selbstauskunft der Anwendung und kein unabhängiger Nachweis der Datenbank (Issue #447).

Der Cron Job `vorneq-conversations-purge` führt täglich um 03:17 Uhr UTC `privacy_purge` aus. Am 02.01.2027 wurde er nach der Migration mit dem damaligen Stand von `main` (`80ce35ed`) neu gebaut; ein Lauf mit diesem Build steht noch aus (gemeldet). Er wird **nicht** von `deploy.yml` aktualisiert: Nach Änderungen an der Löschung in Render unter „Deploys“ mit „Manual Build“ neu bauen, nicht mit „Trigger Run“ (löscht sofort), und nach dem nächsten Lauf die Zeile `PRIVACY_PURGE release=` prüfen.

`render.yaml` beschreibt diese Dienste nicht und darf nicht als Blueprint angewendet werden.

## Funktionen

Stand 25.12.2026, seitdem nicht erneut geprüft, außer den Zeilen zu Research und Marktplatz.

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
| Marktplatz: feste Fassungen für Käufer, Auslieferungsstopps, Prüfseite | im Einsatz; es gibt noch keinen Kaufweg und kein Produkt mit Datei | Code geprüft, Bestand gemeldet |
| Kontolöschung | Standard im Code: aus; Wert in Render nicht geprüft | Code geprüft |
| Impressum und Datenschutz | nicht veröffentlicht | geprüft |

## Prüfungen vor dem Merge

Regelsatz `VORNEQ-MAIN-PROTECTION-V1`: 13 Pflichtprüfungen, keine Ausnahmen, null vorgeschriebene Reviews. Eine unabhängige Prüfung findet derzeit nicht statt (SC_07).

## Offen

- **C02** und **SC_07** (kritisch), **GOV_BREACH_01**: kein Dokument schließt sie.
- **Bedeutung der Release-Gates:** `DEPLOY_GO=NO` steht weiter in älteren Dokumenten, während einzelne Deploys mit eigener Freigabe laufen. Die Bedeutung regelt `docs/governance/FREIGABEORDNUNG_V1.md`, sobald die dort verlangte Entscheidung des Eigentümers vorliegt. Die Werte selbst bleiben unverändert.
- **Wiederherstellung** aus einer echten Sicherung ist nicht nachgewiesen. Der CI-Test nutzt künstliche Daten.
- **Pillow** (CVE-2026-137940): seit 2027-01-02 mit Version 13.1.0 behoben und mit den Deploys vom selben Tag in den Webdiensten von Staging und Production, außerdem im Build des Cron Jobs. Der Image Worker wurde dabei nicht aktualisiert; er steht auf HOLD und hat einen eigenen Freigabeweg (`docs/operations/WORKER_R3_RELEASE_TIERS.md`).
- **Research in Production einschalten:** eigene Entscheidung des Eigentümers, nach der Erprobung auf Staging.
- **Dateien auf Staging** können bei einem Deploy verloren gehen, solange kein dauerhafter Speicher nachgewiesen ist. Dort nur Testdateien ablegen.
- **200 `MediaAsset`-Einträge in Production ohne Datei:** wahrscheinlich künstliche Daten aus `seed_staging_data`, nicht bestätigt. Sie erscheinen nicht in der öffentlichen Suche.
- **Kontoschließung und rechtlicher Stopp (N3):** Schließt ein Verkäufer ohne fremde Käufer sein Konto, wird seine Datei trotz Stopp gelöscht.

## Unbekannt

Kontostand und offene Reservierungen des Ledgers, aktives KI-Modell, Schema der Ledger-Datenbank, Aufbewahrung der Render-Protokolle.
