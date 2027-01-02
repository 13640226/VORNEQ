# Produktfassungen und Zugriff der Käufer

Stand: 2027-01-02. Status: **seit 2027-01-02 auf Staging und Production ausgerollt**, Commit `80ce35ed`, mit beiden Migrationen. Ein Nachtrag mit `--apply` wurde nicht ausgeführt; auf Staging war er laut Bericht nicht nötig, auf Production hatte kein Produkt eine Datei.

## Befund

| Nr. | Verhalten vorher | Jetzt |
|---|---|---|
| 1 | Verkäufer ersetzt die Datei, der Käufer erhält still eine andere | weiter gesperrt |
| 2 | Verkäufer ändert nur den Text, der Käufer erhält 404 | behoben |
| 3 | Produkt wird aus dem Verkauf genommen, der Käufer erhält 404 | behoben |
| 4 | Die Prüfseite `marketplace/review/<id>/` endete mit Fehler 500, weil ihre Vorlage fehlte. Die Warteschlange führte zur Verwaltung, dort ist keine Freigabe möglich. Ein geändertes Produkt konnte über die Oberfläche also nicht wieder freigegeben werden | behoben |

## Modell

**`ProductRelease`** entsteht bei der Freigabe: Nummer, Datei, SHA-256, Größe, Entscheidung. Sie ändert sich nie. Wird dieselbe Datei erneut freigegeben, entsteht keine zweite Fassung.

`file_reviewed` sagt, ob genau diese Datei geprüft wurde. Bei nachgetragenen Altprodukten steht dort „nein“: Niemand kann beweisen, dass die Moderation damals dieselben Bytes gesehen hat.

**`Entitlement.release`** hält fest, welche Fassung eine Person bekommen hat. Ob das Produkt verkauft wird, spielt für die Auslieferung keine Rolle. Eine Fassung eines anderen Produkts wird nie ausgeliefert.

Verkauft und neu vergeben wird nur, wenn die letzte Fassung die jetzige Datei des Produkts ist. Passt beides nicht zusammen, scheitern Veröffentlichung und neuer Zugriff, bis der Nachtrag (siehe Umstellung) gelaufen ist. Ein ohne Datei freigegebenes Produkt gibt keine frühere Datei aus.

**`DeliveryHold`** ist ein Grund, warum niemand die Dateien eines Produkts erhält: Moderation, Sicherheit oder Recht. Jeder Grund steht für sich und wird einzeln aufgehoben. Solange einer offen ist, wird nichts ausgeliefert.

## Ablauf eines Downloads

1. Zugriff und Stopps prüfen.
2. Datei in eine private Kopie lesen und dabei SHA-256 und Größe berechnen. Über 4 MiB liegt die Kopie in einer temporären Datei, nicht im Arbeitsspeicher.
3. Weicht etwas ab, gibt es 404 und einen Eintrag im Audit-Protokoll, ohne Speicheradresse.
4. Zugriff und Stopps erneut lesen.
5. Genau diese Kopie senden.

Ein Stopp wirkt damit auf jeden Download, der Schritt 4 noch nicht hinter sich hat. **Eine laufende Übertragung wird nicht abgebrochen**, und gesendete Bytes lassen sich nicht zurückholen. Downloads halten keine Datenbanksperre, ein Stopp muss also nie auf sie warten.

Der Preis: Die Übertragung beginnt erst, wenn die ganze Datei gelesen ist. Jeder Download braucht kurz Platz in Dateigröße (höchstens 100 MB) im temporären Speicher.

## Was stoppt die Auslieferung?

| Handlung | Käufer erhält die Datei |
|---|---|
| Verkäufer ändert Text, Preis oder Bild | ja |
| Prüfung lehnt die Änderung ab | ja, außer „Auslieferung stoppen“ ist angekreuzt |
| Superuser beendet den Verkauf | **ja** (vorher nein) |
| Verwaltung: „Ablehnen“ oder „Zurück in Prüfung“ | nein, bis zur nächsten Freigabe |
| Verwaltung: „Auslieferung und Verkauf stoppen“ (Sicherheit, Recht) | nein, bis genau dieser Stopp aufgehoben ist |

Wer den Verkauf wegen einer schädlichen Datei beendet, muss also zusätzlich die Auslieferung stoppen.

Ein Stopp wegen Sicherheit oder Recht setzt das Produkt auf „abgelehnt“. Eine Freigabe ist erst wieder möglich, wenn der Stopp aufgehoben ist. Nach dem Aufheben erhalten Käufer ihre Datei sofort, für den Verkauf ist eine neue Prüfung nötig.

## Wer darf was?

| | Verkäufer, Käufer | Moderation | Sicherheit | Recht | Superuser |
|---|---|---|---|---|---|
| nötig | – | Team + `change_product` | Team + eigenes Recht | Team + eigenes Recht | – |
| Stopp „Moderation“ setzen | nein | ja | nein | nein | ja |
| Stopp „Moderation“ aufheben | nein | nur durch neue Freigabe | nein | nein | ja |
| Stopp „Sicherheit“ setzen, aufheben | nein | nein | ja | nein | ja |
| Stopp „Recht“ setzen, aufheben | nein | nein | nein | ja | ja |
| Verkauf beginnen, normal beenden | nein | nein | nein | nein | ja |
| Prüfseite: lesen, freigeben, ablehnen | nein | ja | ja (jedes Teammitglied) | ja (jedes Teammitglied) | ja |

- Setzen und Aufheben sind getrennte Rechte: `place_security_hold`, `lift_security_hold`, `place_legal_hold`, `lift_legal_hold`. **Nach der Migration hat sie niemand außer Superusern.** Der Eigentümer vergibt sie.
- Enthält eine Sammelaktion einen Stopp ohne Recht, wird keiner aufgehoben.
- Aufgehoben wird ein bestimmter Stopp, nicht „alle“. Eine veraltete Seite kann einen neueren Stopp also nicht aufheben.
- Jede Änderung steht im Audit-Protokoll.
- Offen: Prüfen und freigeben darf weiterhin jedes Teammitglied. Das war schon vorher so.

## Prüfseite

Die Seite trägt einen vom Server signierten Stand: Produkt, Moderator, alle gezeigten Angaben, letzte Entscheidung, SHA-256 und Größe der Datei. Der Link zur Datei und die Entscheidung prüfen beide dagegen. So sind die gelesene, die freigegebene und die ausgelieferte Datei dieselben Bytes. Jede Abweichung verwirft die Entscheidung, auch wenn sich das Änderungsdatum nicht bewegt hat.

Nicht gebunden sind die Bytes des Produktbilds, nur sein Name.

## Umstellung

**Reihenfolge: Merge, Deploy, sofort danach Migration, dann Nachtrag und Cron Job.** Die Migration läuft in der Render Shell, und dort liegt nur der schon ausgerollte Code. Frühere Fassungen verlangten die Migration vor dem Deploy; dafür gibt es keinen Weg. Der Eigentümer hat sich am 2027-01-02 für dieses Vorgehen mit kurzem Zeitfenster entschieden statt für zwei getrennte Ausrollungen. Das ist keine Freigabe der Schritte.

**Im Zeitfenster zwischen Deploy und Migration** enden Profil, Produktseite und Download für alle Angemeldeten mit Fehler 500. Startseite, Marktplatzliste und Besucher ohne Anmeldung sind nicht betroffen. `/health/` antwortet dabei weiter mit 200 und `status: ok` und zeigt nur `schema_all_apps: missing_table`. Umgekehrt arbeitet der alte Code mit der neuen Datenbank weiter. Weder Merge noch Deploy führen die Migration aus.

Jeder Schritt braucht eine eigene Freigabe, zuerst für Staging, danach für Produktion. Die genauen Befehle stehen in `docs/runbooks/production-migrations-shell.md`.

1. Merge nach `main`.
2. Neuen Code ausrollen, zu einer ruhigen Zeit.
3. Sofort danach die Migrationen `marketplace 0003` und `core 0012` ausführen. Sie legen zwei Tabellen und eine leere Spalte an. Die Spalte braucht kurz eine exklusive Sperre auf `core_entitlement`; nach fünf Sekunden Warten bricht der Befehl ab. Es bleibt nichts Halbes zurück, und er kann wiederholt werden. Gelingt die Migration nicht, den alten Code wieder ausrollen. Bis Schritt 5 gilt für alte Produkte die bisherige Regel, ohne Vergleich der Prüfsumme.
4. `python manage.py backfill_product_releases` ausführen. Es ändert nichts und nennt Produkte ohne gültige Freigabe, ohne lesbare Datei oder mit einer Datei, die jünger ist als ihre Freigabe. Es muss dort laufen, wo die Dateien liegen.
5. Mit `--apply` nachtragen. Käufer behalten ihren Zugriff, die Dateien sind ab jetzt gegen Austausch geschützt. Das Kommando listet sie als nie geprüft, bis eine echte Prüfung folgt. Laufender Verkauf geht weiter, ein neuer Verkaufsstart verlangt die Prüfung.
6. Cron Job `vorneq-conversations-purge` neu bauen, vor dem nächsten nächtlichen Lauf.

Das Alter einer Datei ist nur ein Hinweis. Eine unauffällige Datei ist damit nicht bewiesen.

## Zurück

**Zurück heißt: nur den alten Code ausrollen, die Tabellen bleiben.** Der alte Code kennt Stopps nicht. Er liefert gestoppte Produkte trotzdem nicht aus und kann sie nicht veröffentlichen, weil sie nicht freigegeben sind. Gibt das Team ein solches Produkt mit dem alten Code neu frei, endet dieser Schutz.

**Wieder vor: nach jeder Rückkehr zum neuen Code `backfill_product_releases` erneut ausführen**, erst als Bericht, dann mit `--apply`. Der alte Code legt bei einer Freigabe keine Fassung an. Hat er eine neue Datei freigegeben, wird sie bis dahin nicht verkauft und nicht neu vergeben; wer sie beim alten Code erhalten hat, bekommt sie weiter, solange das Produkt im Verkauf ist. Das Kommando nennt solche Produkte und trägt die Datei als nicht geprüft nach. Bestehende Zuordnungen ändert es nicht.

Die Rückmigration ist dafür nicht nötig. Sie löscht Fassungen, Zuordnungen und Stopps; im Audit-Protokoll bleiben die Ereignisse. Sie bricht ab, solange der alte Code danach ein gestopptes Produkt ausliefern oder jemandem eine andere Datei geben würde.

## Vorschlag: Schema-Prüfung vor dem Deploy

Nicht umgesetzt, gehört in einen eigenen PR zur Deploy-Steuerung. `deploy_control.py preflight` darf bereits Workflow-Läufe lesen. Es könnte ohne Datenbankzugang verlangen:

- Enthält der freigegebene Stand gegenüber dem laufenden neue Dateien unter `*/migrations/`, muss ein erfolgreicher Lauf von `migrate-staging.yml` beziehungsweise `migrate-production.yml` vorliegen.
- Der Lauf muss zur selben Umgebung und zum selben Commit gehören und nach der letzten Änderung dieser Dateien gestartet sein.
- Fehlt der Nachweis oder passt er nicht, wird nicht ausgerollt.

Die Freigabe der Migration und die des Deploys bleiben getrennt.

## Grenzen

- Altprodukte ohne Nachtrag werden ohne Vergleich der Prüfsumme ausgeliefert.
- Schließt ein Verkäufer sein Konto, werden seine Dateien gelöscht, auch bei einem offenen rechtlichen Stopp. Hat noch jemand anderes Zugriff auf ein Produkt, lässt sich das Konto nicht schließen.
- Ein Produkt mit Fassung oder Stopp lässt sich in der Verwaltung nicht löschen, auch nicht von Superusern.
- Gesperrte Käufer sehen nur „Download zurzeit nicht verfügbar“, ohne Grund.
- Geprüft wurde mit lokalem Dateispeicher, auf Staging und mit einer Nachbildung von S3, nicht mit dem echten Objektspeicher von Production.

## Offene Entscheidungen des Eigentümers

1. Bekommen Käufer neue Fassungen kostenlos? Bis dahin bleibt das Ersetzen einer Datei gesperrt, auf die andere Zugriff haben.
2. Entschieden am 2027-01-02 (PR #967): Käufer behalten den Zugriff, wenn ein Produkt normal aus dem Verkauf geht.
3. Wie werden Käufer über einen Stopp informiert?
4. Wie laufen Erstattung, Streitfall und Löschverlangen?
5. Wer erhält die vier Rechte für Sicherheit und Recht?
6. Erledigt am 2027-01-02: Migration auf Staging und Production.
