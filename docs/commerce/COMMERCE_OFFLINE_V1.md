# Commerce und Provision: Offline-Modell V1

Stand: 2026-12-30. Status: **Kandidat, nur synthetische Daten.** Kein Tarif ist genehmigt.
Code: `marketplace/commerce/`, Tests: `marketplace/test_commerce_offline.py`.

## 1. Was heute vorhanden ist

| Fähigkeit | Stand auf main `dd21fb09` |
|---|---|
| Produkt, sieben Kategorien, Prüfung und Freigabe | vorhanden (`marketplace/models.py`, `publication.py`) |
| Zugriffsrecht auf eine Datei | vorhanden (`Entitlement`, `delivery.py`) |
| Preis | Zahl **ohne Währung**; die Oberfläche zeigt deshalb nur „Kauf noch nicht möglich“ |
| Bestellung, Zahlung, Provision, Erstattung, Auszahlung, Rechnung | fehlt |
| Profil und Laden eines Verkäufers | fehlt |

Mit einem Test belegte Lücken, die vor dem ersten Verkauf zu schließen sind:

1. **Käufer verlieren ihren Zugriff.** Bearbeitet der Verkäufer das Produkt, wird es wieder „in Prüfung“. Der Download antwortet dann mit 404, obwohl das Zugriffsrecht gültig ist.
2. **Keine Produktversionen.** Seit #959 lässt sich die Datei nicht mehr austauschen, sobald andere Personen Zugriff haben. Eine verbesserte Fassung kann der Verkäufer deshalb nur als neues Produkt anbieten.
3. **Keine Währung am Preis.**

Vorschlag (Entwurf: `docs/marketplace/PRODUKTVERSIONEN_ENTWURF.md`): Der Kauf zeigt auf eine unveränderliche Produktversion. Die Auslieferung prüft das Zugriffsrecht und eine Sperre aus Sicherheits- oder Rechtsgründen, nicht die Veröffentlichung. Beides braucht eine Migration und damit eine eigene Freigabe.

## 2. Modell

- Beträge sind ganze Zahlen in der kleinsten Einheit. Währungen werden nie gemischt.
- Preis = Umsatzsteuer + Provision + Anteil des Verkäufers, immer auf den Cent genau.
- Jede Buchung ist doppelt und ausgeglichen. Buchungen werden nur angehängt.
- Jedes Ereignis hat eine Kennung. Eine Wiederholung bucht nichts, ein anderer Inhalt unter derselben Kennung wird abgelehnt.
- Der Provisionssatz des Kaufs bleibt gültig, auch wenn der Tarif später wechselt.
- Bei einer Teilerstattung wird der verbleibende Betrag neu aufgeteilt. 999 Erstattungen zu 1 Cent ergeben deshalb genau eine volle Erstattung.
- Nach der Haltefrist wird der Anteil auszahlbar. Während eines Zahlungsstreits nicht.
- Geld eines Verkäufers wird nie für einen anderen verwendet. Eine Erstattung nach der Auszahlung wird zur Schuld des Verkäufers und sperrt weitere Auszahlungen.
- Das Modell startet nur mit `test` oder `development`. `staging` und `production` werden abgelehnt.

Die Übersicht trennt Umsatz, Provision, Kosten des Zahlungsdienstes, Umsatzsteuer, Geld der Verkäufer, Schulden der Verkäufer und eigenes Geld. Privatentnahmen sind nicht vorgesehen.

## 3. Was die Provision wirklich bringt

Annahmen: 19 % Umsatzsteuer, Provision auf den Nettopreis, 1,5 % + 0,25 € je Zahlung mit einer Standardkarte aus dem EWR.

| Preis | Umsatzsteuer | Provision 15 % | Verkäufer | Kosten der Zahlung | bleibt der Plattform |
|---|---|---|---|---|---|
| 0,99 € | 0,16 € | 0,12 € | 0,71 € | 0,27 € | **−0,15 €** |
| 1,99 € | 0,32 € | 0,25 € | 1,42 € | 0,28 € | **−0,03 €** |
| 2,99 € | 0,48 € | 0,38 € | 2,13 € | 0,30 € | 0,08 € |
| 4,99 € | 0,80 € | 0,63 € | 3,56 € | 0,33 € | 0,30 € |
| 9,99 € | 1,60 € | 1,26 € | 7,13 € | 0,40 € | 0,86 € |
| 19,99 € | 3,19 € | 2,52 € | 14,28 € | 0,55 € | 1,97 € |
| 49,99 € | 7,98 € | 6,30 € | 35,71 € | 1,00 € | 5,30 € |

Ein einzelner Verkauf trägt sich ab 2,26 € bei 15 %, ab 3,63 € bei 10 % und ab 9,40 € bei 5 %.

Ein Verkäufer mit 200 € Umsatz im Monat bringt nach Zahlung, 2 € Kontogebühr und einer Auszahlung (0,25 % + 0,10 €):

| Verkäufe | Preis | bleibt der Plattform |
|---|---|---|
| 1 | 200 € | 19,50 € |
| 4 | 50 € | 18,74 € |
| 10 | 20 € | 17,24 € |
| 20 | 10 € | 14,74 € |
| 40 | 5 € | 9,54 € |
| 100 | 2 € | **−5,46 €** |

Das Programm V6.0 rechnet für denselben Umsatz mit 30 €. Die Differenz entsteht durch Umsatzsteuer und Zahlungskosten. Betreuung, Moderation, Speicher, Betrugsfälle und Steuern sind noch nicht abgezogen. Das sind Rechenbeispiele, keine Prognosen.

Folgerungen für die Entscheidung:

- Mindestpreis von 2,99 € oder Warenkorb und Guthabenabrechnung für kleine Beträge. Ein Guthaben kann als E-Geld gelten und braucht vorher Rechtsrat.
- 5 % auf Unterstützungszahlungen lohnen sich erst ab 9,40 €.
- Auszahlung einmal im Monat und erst ab einem Mindestbetrag.

## 4. Zahlungsdienst

| | Stripe Connect | Mangopay | Adyen for Platforms |
|---|---|---|---|
| Veröffentlichte Preise | 1,5 % + 0,25 € (EWR-Karten); 2 € je aktivem Konto und Monat; 0,25 % + 0,10 € je Auszahlung | nur auf Anfrage; Dritte nennen ab 249 € im Monat | Interchange++; Mindestrechnung |
| Eignung am Anfang | niedrige feste Kosten | feste Kosten vor dem ersten Umsatz | eher für große Umsätze |

Vorschlag: Stripe Connect als erster Kandidat für einen späteren Test in der Sandbox. Offen sind Haftung bei Streitfällen, Vertrag, Datenverarbeitung und die Höhe der Streitgebühr. Diese stand nicht auf der gelesenen Preisseite. Es wurde kein Konto angelegt.

## 5. Rechtliche Punkte vor jeder echten Zahlung

Kein Rechtsrat. Jeder Punkt braucht eine Prüfung durch Anwalt oder Steuerberatung.

- **Umsatzsteuer:** Bei digitalen Leistungen gilt die Plattform nach Art. 9a der Verordnung (EU) Nr. 282/2011 in den meisten Fällen selbst als Verkäufer. Dann schuldet sie die Steuer auf den ganzen Preis. Das Modell rechnet so.
- **ZAG:** Nimmt die Plattform Geld für Verkäufer auf einem eigenen Konto an und leitet es weiter, ist das grundsätzlich erlaubnispflichtig. Geld der Verkäufer muss daher beim zugelassenen Zahlungsdienst bleiben.
- **DAC7 / PStTG:** Jährliche Meldung bis 31. Januar für Warenverkauf und persönliche Dienstleistungen. Ob rein digitale Produkte darunter fallen, ist zu klären.

## 6. Grenzen

- Der Speicher ist flüchtig. Echte gleichzeitige Zugriffe über mehrere Prozesse sind nicht geprüft; dafür braucht es Datenbanksperren.
- Rechnungen, Steuern anderer Länder, Umrechnung, Guthaben und Abonnements fehlen.
- Der Zahlungsdienst ist nicht angebunden, Gebühren sind Eingaben.
- Die Kategorie `other` hat keinen Satz und wird abgelehnt.

## 7. Entscheidungen des Eigentümers

1. Provision auf Netto- oder Bruttopreis, und die Sätze selbst.
2. Mindestpreis und Haltefrist (im Test 14 Tage).
3. Trägt die Plattform Zahlungs- und Streitkosten?
4. Freigabe des Datenmodells mit Migration.
5. Freigabe eines Sandbox-Kontos beim Zahlungsdienst.

## Quellen, gelesen am 2026-12-30

- Preise: https://stripe.com/en-DE/pricing, https://stripe.com/connect/pricing, https://mangopay.com/pricing, https://www.sharetribe.com/academy/marketplace-payments/mangopay-overview
- Umsatzsteuer: https://www.simmons-simmons.com/en/publications/cl84hpa2o683v0b97j9ml5riq/supplies-of-services-via-online-platforms
- ZAG: https://www.deutsche-startups.de/2015/04/23/ueber-die-erforderlichkeit-einer-bafin-lizenz-fuer-marktplaetze/ (von 2015), https://www.boersen-zeitung.de/recht-kapitalmarkt/wann-ist-die-weiterleitung-von-geld-kein-zahlungsdienst
- DAC7: https://www.forvismazars.com/de/de/services/steuerberatung/global-indirect-tax-umsatzsteuer-und-zoll/umsatzsteuer-im-fokus-aktuelle-meldungen/psttg-und-dac-7-richtlinie
