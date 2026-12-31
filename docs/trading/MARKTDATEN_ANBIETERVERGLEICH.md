# Marktdaten: Anbietervergleich

Stand 2026-12-30. Grundlage sind öffentliche Seiten. **Keine Rechtsberatung, kein Vertrag, kein Schlüssel, kein Kauf.** Vor einer Bestellung muss der Anbieter die geplante Nutzung schriftlich bestätigen: Anzeige für angemeldete Nutzer einer Web-App in Deutschland und der EU.

| Anbieter | Märkte | Kosten laut Website | Nutzung in einer App | Bewertung |
|---|---|---|---|---|
| Yahoo Finance (yfinance) | Aktien, Krypto | kostenlos, inoffiziell | Projekt nennt nur private Nutzung | **ungeeignet** |
| Alpha Vantage | Aktien, Krypto | 25 Anfragen/Tag frei; ab 49,99 USD/Monat | Bedingungen: privat, nicht gewerblich, außer schriftlich vereinbart | nur nach Vereinbarung |
| Twelve Data | Aktien, Krypto, Devisen | Venture 149 USD/Monat (124 jährlich); Basic nur zum Testen | Geschäftstarife umfassen laut Preisseite die Anzeige für App-Nutzer; außerhalb der USA zusätzliche Genehmigung; Weitergabe separat | **Favorit für US-Aktien** |
| CoinGecko | Krypto | Demo 10.000 Aufrufe/Monat; bezahlte Tarife vorhanden | Bedingungen erlauben entgeltliche Produkte mit der API; Quellenangabe Pflicht; Weitergabe des API-Zugangs verboten; Umfang hängt vom Tarif ab | **Favorit für Krypto**, Tarif klären |
| Kraken (öffentliche API) | Krypto | ohne Schlüssel | 720 Kerzen je Intervall, ältere über Dateien; Anzeigerechte nicht gefunden | technisch gut, Recht UNVERIFIED |
| EODHD | Aktien weltweit | intern 499 USD/Monat; Enterprise 2.499 | interner Tarif verbietet die Anzeige nach außen; Vertrieb für Deutsche Börse angekündigt | später für Xetra prüfen |
| Marketstack | Aktien, Tagesdaten | 100 Anfragen/Monat frei; Basic 9,99 USD | gewerbliche Nutzung wird beworben, Umfang der Anzeige unklar | Reserve |

## Offene Widersprüche

- **Twelve Data:** Die Preisseite erlaubt die Anzeige für Nutzer in Geschäftstarifen. Ein Hilfeartikel nennt für bestimmte Tarife ein Verbot der gewerblichen Anzeige für Dritte. Schriftlich klären.
- **CoinGecko:** Die Preisseite war nicht abrufbar. Fremde Vergleiche sagen, die Anzeige für Endkunden brauche den Enterprise-Tarif; die eigenen Bedingungen klingen offener. Schriftlich klären. Zwischenspeichern ist unerwünscht und an Regeln gebunden, für Backtests also wichtig.
- **Xetra:** Die Preisliste der Deutschen Börse nennt für verzögerte Kurse je nach Produkt dreistellige bis vierstellige Beträge im Monat. Deutsche Aktien sind darum kein günstiger Einstieg.

Latenz, Verfügbarkeit und Historientiefe wurden nicht gemessen.

## Empfehlung

1. Oberfläche zuerst mit synthetischen Daten bauen; dafür ist keine Entscheidung nötig.
2. Danach Krypto, weil Märkte rund um die Uhr laufen und Splits entfallen.
3. Danach US-Aktien mit Tagesdaten. Deutsche Aktien erst bei nachgewiesener Nachfrage.

## Quellen

- https://www.alphavantage.co/terms_of_service/ · https://www.alphavantage.co/support/
- https://twelvedata.com/pricing-business · https://support.twelvedata.com/en/articles/5332349-commercial-and-personal-usage
- https://www.coingecko.com/en/api_terms · https://www.coingecko.com/en/api/pricing
- https://docs.kraken.com/api-reference/market-data/get-ohlc-data
- https://eodhd.com/commercial-pricing · https://marketstack.com/pricing
- https://github.com/ranaroussi/yfinance · https://www.mds.deutsche-boerse.com (Preisliste 16_0)
