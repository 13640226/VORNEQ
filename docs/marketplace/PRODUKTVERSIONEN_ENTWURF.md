# Produktfassungen und Zugriff der Käufer

Stand: 2027-01-01. Status: **als Code vorbereitet, nicht ausgerollt**. Migration und Nachtrag der Altdaten brauchen je eine eigene Freigabe des Eigentümers.

## Befund

| Nr. | Verhalten vorher | Jetzt |
|---|---|---|
| 1 | Verkäufer ersetzt die Datei, der Käufer erhält still eine andere | weiter gesperrt |
| 2 | Verkäufer ändert nur den Text, der Käufer erhält 404 | behoben |
| 3 | Produkt wird aus dem Verkauf genommen, der Käufer erhält 404 | behoben |
| 4 | Die Prüfseite `marketplace/review/<id>/` endete mit Fehler 500, weil ihre Vorlage fehlte. Die Warteschlange führte zur Verwaltung, dort ist keine Freigabe möglich. Ein geändertes Produkt konnte über die Oberfläche also nicht wieder freigegeben werden | behoben |

## Modell

Bei der Freigabe entsteht eine `ProductRelease`: Nummer, geprüfte Datei, SHA-256, Größe, Entscheidung. Sie ist danach unveränderlich, nur die Sperre kann sich ändern. Wird dieselbe Datei erneut freigegeben, entsteht keine zweite Fassung.

`Entitlement.release` hält fest, welche Fassung eine Person bekommen hat. Ausgeliefert wird diese Fassung, solange der Zugriff gültig und die Fassung nicht gesperrt ist. Ob das Produkt verkauft wird, spielt keine Rolle.

## Was stoppt die Auslieferung?

| Handlung | Käufer erhält die Datei |
|---|---|
| Verkäufer ändert Text, Preis oder Bild | ja |
| Prüfung lehnt die Änderung ab | ja, außer „Auslieferung stoppen“ ist angekreuzt |
| Superuser beendet den Verkauf | **ja** (vorher nein) |
| Verwaltung: „Ablehnen“ oder „Zurück in Prüfung“ | nein, bis zur nächsten Freigabe |
| Verwaltung: „Auslieferung und Verkauf stoppen“ (Sicherheit, Recht) | nein, bis ein Superuser sie wieder freigibt |

Wer den Verkauf wegen einer schädlichen Datei beendet, muss also zusätzlich die Auslieferung stoppen.

Stoppen darf das Team, freigeben nach einer Sperre wegen Sicherheit oder Recht nur ein Superuser. Jede Änderung steht im Audit-Protokoll.

## Prüfseite

Die Entscheidung gilt nur für den Stand, den die Moderation gesehen hat. Ändert der Verkäufer inzwischen etwas, wird sie abgelehnt. Die Datei ist für das Team abrufbar, solange das Produkt auf Prüfung wartet. Ist sie nicht lesbar, wird nichts freigegeben.

## Umstellung

1. Code und Migrationen `marketplace 0003`, `core 0012` ausrollen. Beide legen nur an: eine Tabelle, eine leere Spalte. Bis Schritt 3 gilt für alte Produkte die bisherige Regel.
2. `python manage.py backfill_product_releases` ausführen. Es ändert nichts und nennt Produkte ohne gültige Freigabe oder ohne lesbare Datei. Es liest jede Datei einmal und muss dort laufen, wo die Dateien liegen.
3. Mit `--apply` nachtragen.

Zurück geht es mit `migrate core 0011` und `migrate marketplace 0002`. Produkte und Zugriffe bleiben erhalten, Fassungen und Sperren gehen verloren: **gesperrte Dateien vorher aus dem Verkauf nehmen.**

## Grenzen

- Die Auslieferung vergleicht die Prüfsumme nicht bei jedem Download. Direkte Änderungen im Speicher fallen nicht auf.
- Gesperrte Käufer sehen nur „Download zurzeit nicht verfügbar“, ohne Grund.

## Offene Entscheidungen des Eigentümers

1. Bekommen Käufer neue Fassungen kostenlos? Bis dahin bleibt das Ersetzen einer Datei gesperrt, auf die andere Zugriff haben.
2. Wie werden Käufer über eine Sperre informiert?
3. Freigabe der Migration, zuerst in Staging.
