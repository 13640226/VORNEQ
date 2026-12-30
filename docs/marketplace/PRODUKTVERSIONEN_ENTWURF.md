# Produktversionen und Zugriff der Käufer — Entwurf

Stand: 2026-12-30. Status: **DESIGN_ONLY**. Braucht eine Migration und damit eine eigene Freigabe.

## Befund

| Nr. | Verhalten auf main `5af944c0` | Stand |
|---|---|---|
| 1 | Der Verkäufer ersetzt die Datei, der Käufer erhält still eine andere | mit diesem Patch gesperrt |
| 2 | Der Verkäufer ändert nur den Text, das Produkt geht in Prüfung, der Käufer erhält 404 | offen |
| 3 | Wird ein freigegebenes Produkt aus dem Verkauf genommen, erhält der Käufer ebenfalls 404 | offen |

Heute gibt es keinen Kauf. Außerhalb der Tests ruft kein Code `grant_entitlement` auf. Betroffen wären also nur von Hand vergebene Zugriffe.

## Sofortmaßnahme

Haben andere Personen einen Zugriff auf das Produkt, auch einen ruhenden, lehnt das Formular Ersetzen und Entfernen der Datei ab. Texte, Preis und Bild bleiben änderbar.

Dieselbe Regel gilt in der Verwaltung. Bearbeiten und `grant_entitlement` sperren dieselbe Produktzeile, damit kein Zugriff zwischen Prüfung und Speichern entsteht. Nicht abgedeckt sind direkte Änderungen in der Datenbank oder im Speicher und Code, der Zugriffe ohne `grant_entitlement` anlegt.

Punkt 2 wird bewusst **nicht** durch eine gelockerte Auslieferung gelöst. „In Prüfung“ kann auch bedeuten, dass die Moderation ein Produkt wegen eines Verdachts zurückgesetzt hat. Die Daten unterscheiden beides nicht. Eine Lockerung könnte gesperrte Dateien ausliefern.

## Zielmodell

`ProductRelease` (nur anlegen, nie ändern):

| Feld | Bedeutung |
|---|---|
| `product`, `number` | fortlaufend, eindeutig |
| `file`, `sha256`, `size` | genau die geprüfte Datei |
| `review` | Entscheidung, die diese Fassung freigegeben hat |
| `blocked_at`, `blocked_reason` | Sperre aus Sicherheits- oder Rechtsgründen |

`Entitlement` erhält `release`. Ausgeliefert wird, wenn das Zugriffsrecht gültig ist und die Fassung freigegeben und nicht gesperrt ist. Ob das Produkt gerade verkauft wird, spielt keine Rolle.

## Umstellung

1. Tabelle anlegen, Felder leer erlaubt.
2. Für jedes freigegebene Produkt mit Datei eine Fassung 1 mit Prüfsumme anlegen. Fehlende Dateien melden, nicht überspringen.
3. Bestehende Zugriffe verknüpfen.
4. Auslieferung umstellen, danach Feld verpflichtend machen.

Jeder Schritt ist einzeln umkehrbar, solange Schritt 4 nicht erfolgt ist.

## Abnahme

- Käufer erhält nach Textänderung, neuer Fassung und Verkaufsstopp dieselben Bytes.
- Eine Sperre wirkt sofort für alle.
- Ungeprüfte Fassungen werden nie ausgeliefert.
- Löschen des Verkäuferkontos bleibt gesperrt, solange andere Zugriff haben (heute schon so).

## Entscheidungen des Eigentümers

1. Bekommen Käufer neue Fassungen kostenlos?
2. Wer darf sperren, und wie wird der Käufer informiert?
3. Freigabe der Migration, zuerst in Staging.
