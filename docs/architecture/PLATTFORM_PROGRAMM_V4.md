# VORNEQ Plattformprogramm V4 — Reifegrad, Abhängigkeiten, Freigabegrenzen

Stand: 2026-12-31, nach den Merges von #948, #960, #959, #955, #958, #954, #944, #947, #952 und #949.
Testzahlen und Codezeilen in Abschnitt 1 sind vom 2026-12-30 (`main` `5af944c0`), sofern nicht anders genannt.
Dieses Dokument erteilt keine Freigabe. Alle Holds bleiben bestehen.

## 1. Reifegrad je Modul

Vergeben wird die höchste Stufe, für die ein Beleg vorliegt. M4 heißt hier: im
Code eingebunden, in CI getestet und Teil des Standes, der auf Staging läuft.
M5 bräuchte einen Funktionsnachweis auf Staging; für kein Modul liegt einer vor.
Zahlen: Testmethoden im Modulverzeichnis, Codezeilen ohne Tests und Migrationen.

| Modul | Stufe | Tests | Zeilen | Beleg und Grenze |
|---|---|---:|---:|---|
| core | M4 | 657 | 13.298 | größte Querabhängigkeit, siehe Abschnitt 2 |
| ai_core: Chat | M4 | 1539 gesamt | 20.581 gesamt | Production-Chat antwortet laut Eigentümer; hier nicht geprüft |
| ai_core: Bild | M3 | in ai_core | in ai_core | in Production im Code gesperrt; Worker-Freigabe offen (#881) |
| ai_core: Sprache | M2 | in ai_core | in ai_core | nur Attrappe |
| ai_ledger | M4 | 340 | 3.410 | Tagesgrenzen vorhanden, Monatsgrenze fehlt |
| platform_shell | M4 | 153 | 1.552 | |
| documents | M4 | 99 | 1.288 | Verwaltung und Rechte; kein PDF- oder Office-Import |
| evidence | M4 | 90 | 3.409 | |
| verification | M4 | 73 | 1.165 | |
| search | M4 | 57 | 1.600 | |
| media | M4 | 39 | 815 | |
| notes | M4 | 29 | 257 | |
| graph | M4 | 26 | 1.225 | |
| profiles | M4 | 26 | 415 | |
| audit | M4 | 7 | 292 | wenig eigene Tests für ein Prüfprotokoll |
| content | M4 | 6 | 516 | wenig eigene Tests |
| memory | M3 | 71 | 1.407 | Standard aus |
| music_studio | M3 | 185 | 2.090 | Standard aus, alle vier Schalter |
| financial_research | M2 | 0 | 114 | LAB, nicht installiert; Rechenkern unter `qualification/` |
| trading_studio (#949) | M2 | 85 | — | auf `main`, von der Anwendung nicht benutzt, keine Oberfläche |
| marketplace/commerce (#955) | M2 | 33 | — | auf `main`, von der Anwendung nicht benutzt; Sätze sind Hypothesen |
| Rhythm Studio (#952) | M2 | 24 | 286 | auf `main`, keine Oberfläche; Wiedergabe am Genos nicht geprüft |

`/health/` meldete am 2026-12-30 für beide Umgebungen `ok`. Das ist eine
Selbstauskunft der Anwendung, kein Funktionsnachweis.

## 2. Abhängigkeiten

Gemessen an den Importen außerhalb von Tests.

- `core` ↔ `ai_core`: 36 Importe in die eine, 4 in die andere Richtung.
- `ai_core` ↔ `ai_ledger`: 35 und 18. Die Kostenkontrolle hängt damit vom Code ab, den sie kontrolliert.
- Weitere Kreise: `core` mit `content`, `documents`, `evidence`, `media`, `notes`, `profiles`, `search` und `verification`; `evidence` ↔ `verification`; `ai_core` ↔ `memory`, `search` und `platform_shell`.
- `music_studio` hängt nur an `ai_core` (Musikkern) und `platform_shell`.
- Der Trading-Kern hängt nur an `qualification.financial_research_core`.

Folge: Musik und Trading lassen sich unabhängig entwickeln. Änderungen an `core`,
`ai_core` und `ai_ledger` müssen nacheinander integriert werden.

## 3. Reihenfolge

| Rang | Arbeit | hängt ab von | parallel möglich mit |
|---|---|---|---|
| P0-3 | Live-Test des Widerrufs | LAB-Freigabe | allem |
| P0-4 | Pillow-Ausnahme, Frist 2027-01-31 | Entscheidung des Eigentümers | allem |
| P0-5 | Drift auf Staging klären (#934), dann C02 (#447) | Zugriff auf Render | Entwicklung |
| P0-6 | Ledger-Trennung Stufe 1 mit Monatsgrenze (`LEDGER_TRENNUNG_JE_UMGEBUNG_ENTWURF.md`) | Freigabe, kein Schema nötig | Musik, Trading |
| P1-4 | Trading-Dashboard | Architekturausnahme | Musik |
| P1-6 | Produktversionen im Marketplace | Freigabe der Migration | Musik, Trading |
| P2-2 | zweiter Text-Provider | P0-6, Vertrag, Budget | Musik, Trading |
| P2-3 | Dokumentimport | Sicherheitsentwurf für fremde Dateien | Musik, Trading |

Erledigt: P0-1 (#948), P0-2 (#944), P1-1 (#949), P1-2 und P1-5 (#952). Die Nummern werden nicht neu vergeben.

## 4. Was ohne Freigabe geht und was nicht

| Handlung | Freigabe |
|---|---|
| Lesen, lokal entwickeln, lokal testen, Patch erzeugen | keine |
| Push in einen neuen oder bestehenden Zweig, Draft-PR, PR-Status ändern | einmal je Zweig und Umfang |
| Merge | Kommentar des Eigentümers mit exaktem Head und exakter Base, je PR |
| Neue App, Route, Navigation | Architekturausnahme mit benanntem Umfang |
| Migration, Datenbankzugriff, Deploy, Render-Einstellung | eigene Freigabe je Umgebung |
| Bezahlter Aufruf, Provider, Abonnement | eigene Freigabe mit Betrag und Obergrenze |
| Test gegen lebende Dienste oder Geräte | LAB-Freigabe |
| Ruleset, Sicherheitsausnahme, Schließen von Issues oder PRs | eigene Freigabe je Fall |

Eine Freigabe gilt nie für einen anderen Zweig, SHA oder PR. Prüfungen durch
eine KI ersetzen keine geforderte menschliche Prüfung.

## 5. Kriterium für den Abschluss je Arbeitsstrang

| Strang | fertig, wenn |
|---|---|
| A Governance | #948, #944 und #947 auf `main` (erledigt); Widerruf live belegt; Gültigkeitsdauer bedingter Freigaben entschieden; #939 und #933 entschieden; jede offene Feststellung mit eigenem Nachweis geschlossen oder als Restrisiko angenommen |
| B AI Core | Monatsgrenze aktiv und getestet; Ledger je Umgebung getrennt; eine einzelne bezahlte Staging-Anfrage innerhalb der Obergrenze abgerechnet; Notstopp dabei geprüft |
| C Trading | Kern auf `main` (erledigt); Dashboard erfüllt `docs/trading/TRADING_DASHBOARD_V1_ENTWURF.md`; synthetische Daten überall gekennzeichnet; kein Pfad zu einem Broker |
| D Musik | Rhythm Studio und 6/8 auf `main` (erledigt); exportierte Datei auf einem Genos abgespielt und protokolliert |
| E Bild | Worker-Freigabe (#881) belegt; genau ein bezahltes Bild auf Staging abgerechnet; Pillow ohne Ausnahme |
| F Wissen | Import eines Formats mit Größen-, Typ- und Rechteprüfung; jede Antwort mit Quelle; Löschung geprüft |
| G Oberfläche | alle Studios über eine Navigation erreichbar; de, en, fa vollständig; Tastatur und RTL geprüft; Messwerte statt Schätzungen |
| H Geschäft | Zielgruppe durch Gespräche belegt; Kostenmodell mit genannten Annahmen; Preisentscheidung des Eigentümers |

Abbruch in jedem Strang: rote Pflichtprüfung, veränderter Head oder Base,
unerwartete Kosten, unklare Datenbankidentität oder eine Freigabe, deren Umfang
nicht passt.

## 6. Befunde dieses Durchgangs

| Befund | Beleg | Folge |
|---|---|---|
| Staging läuft auf `75d60bc2`, freigegeben war `c999077f` | `/health/` am 2026-12-30; kein Deployment-Eintrag für `75d60bc2` | #934 ist weiter aktuell. Der Unterschied besteht aus 8 Dokumentationsdateien, kein Anwendungscode |
| Production läuft auf dem freigegebenen `c999077f` | `/health/` und Deployment vom 2026-12-25 | keine Abweichung |
| Pillow 13.0.0 ist die neueste Version auf PyPI | Paketindex am 2026-12-30 | Es gibt keine Version zum Aktualisieren. Einige Verzeichnisse nennen 13.1.0; diese ist nicht veröffentlicht |
| Die Pillow-Ausnahme endet am 2027-01-31 | `.github/workflows/security.yml` | Danach schlägt die Pflichtprüfung `dependencies` fehl und kein PR ist mehr mergebar. `PIL.ImageMath` wird im Code nicht benutzt |
| Auf einem gemeinsamen Ledger-Konto kann Staging das Production-Budget aufbrauchen; Abrechnungen prüfen die Umgebung nicht | Versuch auf Wegwerf-PostgreSQL, 2026-12-30 | Trennung nach `LEDGER_TRENNUNG_JE_UMGEBUNG_ENTWURF.md` vor jeder bezahlten Staging-Anfrage |
| Nach jedem Wechsel aus dem Draft-Status bleibt eine alte, fehlgeschlagene Bewertung am Head; der PR ist dann `UNSTABLE` | #948 bis #949, Läufe von `merge-authorization.yml` | Der vertrauenswürdige Lauf muss einmal wiederholt werden. Eine dauerhafte Lösung braucht eine Änderung des Workflows |
| Die Datenbankidentität ist nicht unabhängig belegt | #447, letzter Kommentar | C02 bleibt offen |

## 7. Offene Entscheidungen des Eigentümers

1. Pillow vor dem 2027-01-31: Erscheint bis dahin keine korrigierte Version, muss die Ausnahme befristet erneuert werden. Das vorbereitete gepatchte Paket behebt den Fehler, aber nicht die Prüfung, weil `pip-audit` nur Versionsnummern vergleicht (`docs/security/PILLOW-CVE-2026-137940.md`, Vorlage: `docs/security/PILLOW_ENTSCHEIDUNG_BIS_2027-01-31.md`).
2. Architekturausnahme für ein Trading-Dashboard: `docs/trading/DASHBOARD_FREEZE_AUSNAHME_ANTRAG.md`.
3. Unklarer Merge-Ausgang sperrt denselben Commit dauerhaft (D3 aus dem Submission Journal).
4. Schließen von #933 und #939 ohne Merge.

Bereits entschieden, aber noch nicht umgesetzt: getrenntes Ledger je Umgebung (ADR-022, 2026-12-07).
