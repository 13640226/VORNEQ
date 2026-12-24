# SEARCH-01 – Eine Suche endet nie im Leeren

Production hat noch keine öffentlichen Einträge. Die große Suche der Startseite führte deshalb auf eine leere Seite.

- **Öffentliche Quellen:** Der Knopf „In öffentlichen Quellen suchen“ zeigt bis zu drei Wikipedia-Artikel mit Link,
  Auszug, Herkunft und Lizenz, getrennt von den Ergebnissen aus VORNEQ. Nur auf Klick (POST mit CSRF), nie bei einer
  normalen Suche. An Wikipedia gehen nur die Suchwörter; die Anfrage stellt der Server. Erkannte persönliche Daten
  werden nicht gesendet.
- **KI fragen:** öffnet den Chat mit den Suchwörtern im Eingabefeld. Sie stehen hinter `#` in der Adresse und
  erreichen den Server so nicht. Gesendet wird nichts automatisch. Gäste melden sich zuerst an.
- **Darstellung:** Symbole statt „?“ bei Raster und Liste (nur mit Ergebnissen), „Filter anwenden“ steht bei den Filtern.

Gezeigt wird ein Artikel nur, wenn Titel oder Anfang die Suchwörter nennen (SEARCH-02). Seiten, die ein Wort nur
irgendwo erwähnen, entfallen; dann können es auch weniger als drei sein.

Grenzen: 40 Anfragen je Minute für alle zusammen, damit der Chat genug vom Wikimedia-Limit behält. Treffer liegen
10 Minuten im Cache, unter einem Hash der Suchwörter. Kein Modellaufruf, keine Kosten.

Abschalten ohne Release: `VORNEQ_SEARCH_PUBLIC_SOURCES_ENABLED=false`.

# DISCOVER-01 – Themen statt leerer Seiten

„Entdecken“ und „Wissen“ zeigten in Production nur „keine Ergebnisse“. Ohne Suchwort und Filter stehen dort jetzt
zwölf feste Themen in vier Gruppen. Jedes öffnet die Suche; erst dort entscheidet die Person über öffentliche Quellen
oder den KI-Chat. Eigene Einträge stehen immer darüber. Die Liste liegt in `apps/search/topics.py`.
