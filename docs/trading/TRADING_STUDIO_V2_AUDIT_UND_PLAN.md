# VORNEQ Trading Studio V2 — Audit T0 und Umsetzungsplan

Datum: 2026-12-30. Basis: main `18396712612125750e436d75ae284afdde07f203`. Branch `feat/trading-studio-v2`.

**Nur Paper Trading.** Kein Echtgeld, kein Broker, keine Zugangsdaten, keine bezahlte API, keine Migration, kein Deploy.

## 1. Kurzfassung

Einen Trading-Bereich für Aktien oder Krypto gab es bisher nicht. Vorhanden ist ein kleines, sauber abgegrenztes Forschungslabor: ein synthetischer EUR/USD-Datensatz, eine SMA-Regel, höchstens ein Trade. Es ist kein Produkt und keine allgemeine Backtest-Engine. Dieser Branch ergänzt einen neuen, getrennten Rechenkern (Phase T1) und ändert das Labor nicht.

## 2. Bestand vor diesem Branch

| Bestandteil | Fundstelle | Einstufung |
|---|---|---|
| Synthetische Kursdaten, Prüfungen, Digests (nur EUR/USD, 1h) | `qualification/financial_research_core/core.py`, `contracts.py` | IMPLEMENTED, nur Labor |
| SMA-Regel und Ein-Trade-Simulation | `strategy.py`, `fixture.py` | IMPLEMENTED, nur Labor |
| Unabhängige Gegenrechnung, Wiederholung im eigenen Prozess | `oracle.py`, `replay.py`, `validity.py` | IMPLEMENTED, nur Labor |
| Django-Anbindung mit Zugangsprüfung | `apps/financial_research/lab_*.py` (114 Zeilen mit `__init__.py`) | PARTIAL: nur über Test-URLconf erreichbar |
| Labor-Dashboard, de/en/fa | `templates/financial_research/lab_dashboard.html`, `_dashboard_preview.html` | MOCK_ONLY |
| Karte „Financial Intelligence Studio" auf der Startseite | `apps/platform_shell/vorneq_app.py`, `config/index_composition.py` | DESIGN_ONLY: `LAB_ONLY`, ohne Link |
| Tests | drei Dateien in `apps/ai_core/tests/`, `config/tests/test_index_v12_b6_financial_lab.py` (106 Testmethoden) | IMPLEMENTED |
| Aktien, Krypto, Watchlist, Portfolio, Orders, Risikolimits | – | MISSING |
| Datenbankmodelle, produktive Routen, API | – | MISSING |
| Marktdaten-Anbieter, Diagrammbibliothek | – | MISSING |
| Broker oder echte Finanzverbindung | – | MISSING (richtig so) |
| KI-Analyse für Märkte | – | MISSING; allgemeine KI liegt in `apps/ai_core` |

Zur Abgrenzung: `apps/ai_ledger` verwaltet KI-Kosten und hat mit Trading nichts zu tun. Die älteren Finanz-Branches sind vollständig in main enthalten; Ausnahme ist ein Commit in `test/index-v12-b6-r1-a1-verbose-20261213`, der nicht ausgewertet wurde.

Grenzen des Audits: Suche nach Begriffen, Pfaden, Modellen, Routen und Abhängigkeiten sowie Lektüre der Finanzdateien. Laufende Dienste und Datenbanken wurden nicht geprüft (UNVERIFIED).

## 3. Rahmen, der den Entwurf bestimmt

- Die Content-Security-Policy erlaubt Skripte nur vom eigenen Server. Eine Diagrammbibliothek muss lokal ausgeliefert werden; Inline-Skripte sind ausgeschlossen.
- Dauerhafte Konten brauchen Tabellen, also eine Migration. `MIGRATION_GO=NO`.
- `ARCHITECTURE_FREEZE=HOLD`: eine neue installierte App, Route oder Navigation braucht eine begrenzte Ausnahme.

Darum ist T1 reine Rechenlogik: nicht in `INSTALLED_APPS`, ohne Route, ohne Speicherung.

## 4. Phase T1 — in diesem Branch

`apps/trading_studio/`:

| Datei | Inhalt |
|---|---|
| `market.py` | Instrumente (Aktie, Krypto), geprüfte Kursreihen mit Herkunft, Lücken- und Altersprüfung, synthetische Quelle mit erfundenen Symbolen |
| `indicators.py` | SMA, EMA, RSI, MACD, Bollinger, ATR, VWAP, Stochastik, ADX, OBV, Standardabweichung |
| `paper.py` | Papierkonto, Market-, Limit- und Stop-Orders, Gebühren, Slippage, Risikolimits, Not-Stopp, Protokoll |
| `backtest.py` | Backtest auf demselben Papierkonto, Kennzahlen, Vergleich mit Kaufen und Halten, Walk-Forward |

Zentrale Regeln, jeweils mit Test:

- Eine Order handelt frühestens zur nächsten Eröffnung. Kein Indikator und kein Ergebnis ändert sich, wenn spätere Kurse geändert werden.
- Geld ist `Decimal` in Cent. In 25 zufälligen Verläufen gilt nach jedem Kurs: Eigenkapital = Startkapital + realisiert + unrealisiert.
- Kosten und Rundungen wirken gegen das Konto. Treffen Stop und Gewinnziel in derselben Kerze zu, zählt der Stop.
- Limits werden bei Annahme und erneut zum tatsächlichen Preis geprüft. Nach einem Verlust-Stopp sind nur noch Verkäufe möglich, bis bewusst fortgesetzt wird.
- Dieselbe Order-ID handelt nie zweimal; anderer Inhalt unter derselben ID wird abgelehnt.
- Strategien stammen aus einer festen Liste. Code aus Eingaben oder von einer KI wird nie ausgeführt.
- Ein Test erzwingt die erlaubten Importe: kein Netzwerk, kein Dateizugriff, keine Prozesse, kein Django.

Bekannte Grenzen: nur Kaufpositionen, kein Hebel, eine Kontowährung, keine Splits oder Dividenden, Aktien nur auf Tagesbasis, Feiertage müssen angegeben werden, keine Vorsorge gegen Survivorship-Bias (Sache der Datenquelle). Schutzorders wirken ab der Kerze nach dem Einstieg. Konten leben nur im Speicher; Trennung nach Benutzern ist damit noch nicht nachgewiesen. Unterstützung/Widerstand fehlen.

### Sicherheitsprüfung des Kerns (zweiter Durchgang, 2026-12-30)

Eigene Gegenprüfung; vier Punkte gefunden und in diesem Branch behoben:

| Befund | Wirkung | Korrektur |
|---|---|---|
| Mindestgebühr höher als der Verkaufserlös | Kontostand wurde negativ | Verkauf wird abgelehnt |
| Limit-Order galt bei bloßer Berührung des Limits als ausgeführt | Ergebnisse zu gut | Kurs muss das Limit durchlaufen oder jenseits davon eröffnen |
| Synthetische Kurse konnten einen beliebigen Herkunftsnamen tragen | Verwechslung mit echten Kursen möglich | Kennzeichen wird erzwungen und im Bericht mitgeführt |
| Keine Sperre bei gleichzeitigen Aufrufen | Schutz vor Doppelorders beruhte auf Glück | eine Sperre je Konto, mit Test |

Weiterhin keine Netzwerk-, Datei-, Prozess- oder Django-Zugriffe; ein Test erzwingt die Importliste.

### Ausbau V2.1 (2026-12-30)

Vier Fehler, auf dem Stand `a1929781` nachgestellt und behoben:

| Befund | Wirkung | Korrektur |
|---|---|---|
| Offene Käufe reservierten kein Geld | Zwei Käufe über je 792 bei 1000 Guthaben wurden angenommen | Geld und Limits zählen offene Käufe mit; `reserved`, `buying_power` |
| Volumengrenze galt je Order | Drei Orders kauften 30 statt höchstens 10 | eine Grenze je Kerze für das ganze Konto |
| Ältere Kerze eines zweiten Symbols setzte den Tagesbeginn zurück | Tagesverlust 6 % bei Grenze 5 % ohne Stopp | Kerzen außer der Reihe werden abgelehnt; der Tag läuft nur vorwärts |
| Berührter Stop auf dünner Kerze blieb einfach offen | Verlustbegrenzung verfiel, wenn der Kurs sich erholte | ausgelöster Stop bleibt Market-Order |

Neu:

- Orderstatus `OPEN`, `PARTIALLY_FILLED`, `FILLED`, `REJECTED`, `CANCELLED`, `EXPIRED`. `NEW` entfällt, weil eine Order sofort geprüft wird.
- Teilausführungen; die Mindestgebühr fällt einmal je Order an. Ablaufzeit: Eine Kerze, die später endet, führt die Order nicht mehr aus.
- Alternativen einer Gruppe (Stop und Ziel) werden bei Teilausführung um dieselbe Menge kleiner.
- `on_bars` verarbeitet mehrere Instrumente in einem Schritt. Ausführungen zur Eröffnung kommen vor allem, was innerhalb der Kerze geschieht.
- Limit je Anlageklasse und Chance-Risiko-Verhältnis.
- ROC, CCI, MFI, Donchian, Keltner, Parabolic SAR, Ichimoku und Fibonacci-Rückläufe. Die Chikou-Linie fehlt absichtlich: Sie zeigt den Schlusskurs in der Vergangenheit und wäre hier ein Blick in die Zukunft.
- Backtest über mehrere Instrumente mit einem Konto. Alle Reihen brauchen dieselben Zeiten; Aktien und Krypto lassen sich deshalb nicht mischen.
- Jahresrendite (erst ab einem vollen Jahr), Umschlag und Erwartungswert je Trade.

Nicht enthalten: Kreuzprüfung der neuen Indikatoren gegen eine fremde Bibliothek. Geprüft sind sie gegen eine zweite eigene Rechnung in exakten Brüchen, Parabolic SAR und Fibonacci gegen Handrechnungen.

## 4a. WP1: Genauigkeit und Nachvollziehbarkeit (2027-01-02)

Lokaler Stand auf `7bdc47e4`, nur Rechenkern und Tests. Dieser Abschnitt ergänzt Abschnitt 4 und geht ihm vor, wo beide sich widersprechen.

### Namen

| Name | Bedeutung |
|---|---|
| Trading Studio | der Rechenkern `apps/trading_studio`; keine App, keine Route, keine Speicherung |
| Financial Research Lab | das ältere Labor in `qualification/financial_research_core` und `apps/financial_research`; eigene Regeln, nicht mit dem Trading Studio verrechnet |
| Financial Intelligence Studio | Karte auf der Startseite (Entwurf ohne Link) und Titel des Labor-Dashboards; nicht das Trading Studio |
| Paper Trading | die Funktion: ein simuliertes Konto mit erfundenen Kursen, kein eigenes Produkt |
| Synthetisch | erfundene Kurse; Ergebnisse sagen nichts über einen Markt |

### Was die Angaben bedeuten

- **Volumengrenze:** Sie kommt aus der letzten abgeschlossenen Kerze. Das Volumen der laufenden Kerze ist bei ihrer Eröffnung unbekannt. Auch das ist ein Modell und keine Beobachtung eines Orderbuchs.
- **Zeit einer Ausführung:** `AT_OPEN` hat eine Zeit. `INSIDE_BAR` hat nur ein Intervall. Dass Stops vor Zielen zählen, ist eine vorsichtige Annahme und keine beobachtete Reihenfolge.
- **Fortsetzen:** `resume` beginnt Tagesverlust und Drawdown neu und wird mit Grund gezählt. `max_total_loss` ist aus; eingeschaltet misst es immer ab dem Startkapital, und kein Fortsetzen hebt es auf.
- **Verlustgrenzen sind Auslöser:** Geprüft wird am Ende einer Kerze, verkauft wird nichts zwangsweise. Der tatsächliche Verlust kann größer sein; `Breach` nennt beides.
- **Identität:** Digests zeigen, ob Eingaben und Ergebnis gleich sind, nicht ob sie richtig sind. Der Code-SHA ist eine Angabe des Aufrufers (`STATED_BY_CALLER`) und wird nicht geprüft.
- **Versuche:** Walk-Forward behält jeden Versuch je Abschnitt. Versuche außerhalb dieses Aufrufs kennt es nicht.
- **Vergleichsmaße:** Cash, voll investierter Kauf und gleiche mittlere Beteiligung. Die Beteiligung ist die tatsächliche im Mittel, nicht der Anteil je Einstieg (Vorgabe 20 %). Sie steht erst am Ende fest; so hätte niemand handeln können. Keines der Vergleichsmaße beachtet die Volumengrenze.
- **`time_in_market` und `capital_exposure`** sind verschieden: Anteil der Kerzen mit irgendeiner Position und mittlerer investierter Anteil des Eigenkapitals.
- **Verhältniszahlen** in `ratios` erscheinen erst ab 30 gültigen Beobachtungen. 30 ist eine Anzeigeregel und kein Nachweis. Es gibt keine Konfidenzintervalle und keine Wahrscheinlichkeiten. `win_rate`, `profit_factor` und `expectancy` bleiben als Rohwerte ohne diese Schwelle im Bericht; anzuzeigen ist `ratios`.

### Bekannte Unbekannte

| Offen | Folge |
|---|---|
| Echte Spreads, Orderbuchtiefe, Marktwirkung, Verzögerung | Slippage ist ein fester Satz; echte Kosten können höher sein |
| Verlauf innerhalb einer Kerze | Reihenfolge mehrerer Ausführungen in einer Kerze ist Annahme |
| Erster Kurs eines Instruments | davor ist kein Volumen bekannt; eine Order vor der ersten Kerze wird abgelehnt |
| Zusammenhang aufeinanderfolgender Renditen | Sharpe und Sortino rechnen mit unabhängigen Renditen |
| Mehrfaches Ausprobieren | die Zahl der Versuche ist sichtbar, das Ergebnis wird nicht dafür korrigiert |
| Splits, Dividenden, Zinsen, Steuern, Währungen | nicht modelliert |
| Ende des Programms | Konto, Grenzen und Protokoll gehen verloren; ein neues Konto weiß nichts vom alten |
| Übereinstimmung mit echten Märkten | nicht geprüft; es gibt nur synthetische Kurse |
| Decimal-Einstellungen des Aufrufers in `indicators.py` | dort wird mit fester Genauigkeit, aber der Rundungsart des Aufrufers gerechnet, wenn eine Funktion direkt aufgerufen wird; Konto und Backtest legen beides fest |

Zwölf Tests in `test_core.py` legen das kleine Volumen noch auf die laufende Kerze und schlagen deshalb fehl, bis der Eigentümer über die Anpassung ihrer Eingaben entschieden hat. Dieselben Szenarien mit unveränderten Erwartungen stehen in `test_wp1_thin_bars.py`.

## 5. Nächste Phasen

| Phase | Inhalt | Voraussetzung |
|---|---|---|
| T2 Marktdaten | Vergleich: `MARKTDATEN_ANBIETERVERGLEICH.md`; Adapter mit aufgezeichneten Antworten, danach Netzwerkzugriff | Eigentümer wählt Anbieter; Freigabe für Netzwerk und mögliche Kosten |
| T3 Oberfläche | Entwurf: `TRADING_DASHBOARD_V1_ENTWURF.md`; Dashboard de/en/fa mit RTL, Kerzen und Volumen, Backtest-Formular, zuerst nur mit synthetischen Daten und ohne Speicherung | Ausnahme vom Architecture Freeze für App und Route; lokale Diagrammbibliothek |
| T4 Konten | Modelle für Konto, Order, Ausführung; Trennung je Benutzer; Sperren und Transaktionen | Freigabe der Migration |
| T5 KI-Assistent | Erklärungen auf Basis berechneter Werte; Marktdaten und Nachrichten gelten als nicht vertrauenswürdig; KI-Ausgabe kann keine Order auslösen | Budgetfreigabe |
| T6 Strategie-Studio | Kombination geprüfter Regeln, Parametersuche nur mit Walk-Forward | T3, T4 |
| Broker | nicht geplant | `BROKER_EXECUTION_GO=NO` |

Vor jeder Veröffentlichung ist rechtlich zu klären, ob Analysen oder Signale als Anlageberatung oder Anlageempfehlung gelten (EU/Deutschland). Das ist hier nicht geprüft.

`REAL_TRADING_GO=NO`; `BROKER_EXECUTION_GO=NO`; `LIVE_RELEASE_HOLD=PRESERVED`; `FINANCIAL_OPERATIONAL_HOLD=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `MERGE_GO=NO`.
