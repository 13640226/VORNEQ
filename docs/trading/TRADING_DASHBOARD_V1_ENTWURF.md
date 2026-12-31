# Trading Dashboard V1 — Entwurf und Abnahmekriterien

Datum: 2026-12-30. **DESIGN_ONLY / OWNER_REVIEW_PENDING.** Nichts davon ist umgesetzt. Die Umsetzung braucht eine begrenzte Ausnahme vom Architecture Freeze (Entscheidung D2).

## 1. Umfang der beantragten Ausnahme

- Eine neue Django-App und eine Route, nur in der Entwicklungsumgebung, abgesichert wie das bestehende Finanzlabor (fester Schalter, Umgebung, bestimmtes Benutzerkonto; auf Render nicht erreichbar).
- Nur synthetische Daten. Keine Migration, keine Speicherung, kein Netzwerkzugriff, keine Änderung an Startseite oder Navigation.
- Die Ausnahme endet mit der Abnahme von V1. Alles Weitere wird neu entschieden.

## 2. Ablauf für den Nutzer

V1 beantwortet eine Frage: **Wie hätte sich diese Regel auf diesem Kursverlauf verhalten?**

1. Demo-Instrument wählen (Aktie oder Krypto), Zeitraster, Kursverlauf (Seed).
2. Kerzen, Volumen und bis zu drei Indikatoren ansehen.
3. Regel, Größe, Stop, Gewinnziel und Kosten einstellen; Backtest starten.
4. Ergebnis lesen: Verlauf des Kontos, Vergleich mit Kaufen und Halten, Risiko, Trades.

Manuelle Papierorders brauchen ein dauerhaftes Konto. Sie erscheinen in V1 nicht als funktionslose Knöpfe, sondern folgen mit T4.

## 3. Seitenaufbau

| Bereich | Inhalt | Quelle im Kern |
|---|---|---|
| Kopfzeile, immer sichtbar | „Papierhandel mit erfundenen Kursen" | `Series.synthetic` |
| Auswahl | Instrument, Zeitraster, Seed | `market.py` |
| Diagramm | Kerzen, Volumen, Indikatoren, Ein- und Ausstiege | `Series`, `indicators.py` |
| Einstellungen | Regel aus fester Liste, Größe, Stop, Gewinnziel, Gebühr, Slippage | `Plan`, `Costs`, `Limits` |
| Ergebnis | Rendite, Vergleich, größter Rückgang, Trefferquote, Profitfaktor, Gebühren | `Report` |
| Risiko | aktive Limits, ausgelöster Stopp mit Grund | `Limits`, `Report.halted` |
| Trades | Zeit, Seite, Menge, Preis, Gebühr, Ergebnis | benötigt Ergänzung in `Report` |

Reihenfolge auf dem Telefon: Kopfzeile, Diagramm, Einstellungen, Ergebnis, Trades. Watchlist, Marktübersicht und Nachrichten entfallen in V1: Mit erfundenen Kursen haben sie keinen Nutzen.

## 4. Technik

- Serverseitig gerenderte Seite; Formular per POST mit CSRF. Ohne JavaScript bleiben Kennzahlen und eine Kurstabelle nutzbar.
- Diagramm als eigenes SVG vom Server. Das erfüllt die Content-Security-Policy ohne neue Abhängigkeit. Eine Bibliothek erst, wenn Zoom und Live-Kurse gebraucht werden.
- Feste Obergrenzen: höchstens 500 Kerzen je Anfrage, eine Berechnung je Anfrage, Zeitgrenze, Drosselung je Benutzer.
- Zahlen je Sprache formatiert; Diagramme und Zahlen bleiben auch auf Persisch links-nach-rechts.

## 5. Zustände

| Zustand | Anzeige |
|---|---|
| Kein Trade | „Diese Regel hat hier nicht gehandelt." Kennzahlen bleiben leer, nie 0 |
| Zu wenig Daten | welcher Indikator wie viele Kerzen braucht |
| Limit ausgelöst | Zeitpunkt und Grund |
| Ungültige Eingabe | Hinweis am Feld, Eingaben bleiben erhalten |
| Berechnung nicht möglich | allgemeiner Hinweis ohne technische Details |

## 6. Abnahmekriterien

1. In Production und Staging antwortet die Route mit 404; ohne Schalter oder mit anderem Konto ebenso.
2. Der Hinweis auf erfundene Kurse steht auf jeder Seite und in jedem Ergebnis, in Deutsch, Englisch und Persisch.
3. Die Seite zeigt genau die Zahlen des Kerns; ein Test vergleicht beide.
4. Fehlende Kennzahlen erscheinen als „nicht aussagekräftig".
5. Kein Text verspricht Gewinn oder gibt eine Empfehlung.
6. Nur Werte aus festen Listen und geprüften Bereichen werden angenommen; unbekannte Felder führen zur Ablehnung.
7. Bedienbar mit Tastatur und Screenreader; Farben sind nie das einzige Merkmal für Gewinn oder Verlust.
8. Fehlerfrei bei 375, 768 und 1440 Pixeln Breite, in RTL und LTR, hell und dunkel.
9. Keine Datenbankabfrage außer Anmeldung und Sitzung; kein ausgehender Netzwerkaufruf.
10. Die Antwort bleibt bei 500 Kerzen unter einer noch festzulegenden Grenze; Vorschlag: 2 Sekunden.
