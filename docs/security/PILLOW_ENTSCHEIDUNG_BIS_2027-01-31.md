# Pillow CVE-2026-137940 — Entscheidungsvorlage

> **Erledigt am 2027-01-02 über Weg A.** Pillow 13.1.0 ist erschienen und eingetragen, die Ausnahme ist entfernt. Nachgestellt mit den offiziellen Paketen: 13.0.0 stürzt bei `INT32_MIN / -1` ab, 13.1.0 nicht. Die Freigabe für Weg B wird nicht gebraucht. Der Text darunter bleibt als damaliger Stand.

Stand: 2026-12-30. Ändert keine Ausnahme und keine Prüfung.

## Lage

- Betroffen sind alle Versionen bis einschließlich 13.0.0. Das ist am 2026-12-30 die neueste Version im Paketindex. Einige Verzeichnisse nennen 13.1.0 als korrigiert; diese Version ist nicht veröffentlicht.
- Der Fehler liegt in `ImageMath` (Division und Rest bei `INT32_MIN / -1`) und führt zum Absturz des Prozesses.
- Die Ausnahme endet am 2027-01-31. Ab dem 2027-02-01 schlägt die Pflichtprüfung `dependencies` fehl; dann kann kein PR gemergt werden, auch kein Sicherheits-Fix.

## Erreichbarkeit

| Prüfung | Ergebnis |
|---|---|
| `ImageMath` oder `_imagingmath` im VORNEQ-Code | kein Treffer |
| Andere Module innerhalb von Pillow, die `ImageMath` benutzen | keine |
| Installierte Pakete der CI-Umgebung, die `ImageMath` nennen | keine |
| Stellen, an denen VORNEQ fremde Bilder öffnet | Profilbild, Dateianhang, erzeugtes Bild; alle nutzen nur `Image.open`, Prüfung und Umwandlung |

`ImageMath` wertet Ausdrücke aus, die ein Programm übergibt; ein Bild allein löst
keine Auswertung aus. Der Fehler ist nach dieser Prüfung nicht erreichbar. Nicht
abgedeckt sind dynamisch geladene Module und Pakete außerhalb der Sperrdatei.

## Wege

| Weg | Wirkung | Aufwand | Bewertung |
|---|---|---|---|
| A: auf eine veröffentlichte korrigierte Version aktualisieren | löst alles | klein | bevorzugt, sobald sie erscheint |
| B: Ausnahme eng und kurz erneuern | hält die Prüfung für alle anderen Meldungen scharf | klein | sinnvoll, wenn A bis Ende Januar fehlt |
| C: eigenes gepatchtes Paket einsetzen | behebt den Fehler | mittel | allein nicht genug: `pip-audit` vergleicht nur Versionen, die Ausnahme bliebe nötig |
| D: `ImageMath` beim Start sperren | macht den Fehler auch bei künftigem Code unerreichbar | klein | gute Ergänzung zu B, ersetzt sie nicht |
| E: nichts tun | alle Merges ab 2027-02-01 blockiert | — | nicht empfohlen |

Vorschlag: wöchentlich auf A prüfen. Fehlt A am 2027-01-24, dann B bis höchstens
2027-03-31 zusammen mit D.

## Freigabetext für Weg B, erst bei Bedarf

```
OWNER-DECISION PILLOW-CVE-2026-137940-EXTENSION-01
NEW_EXPIRY = 2027-03-31
CONDITION = keine korrigierte Version auf PyPI am Tag der Änderung
SCOPE = nur CVE-2026-137940, nur requirements-audit.lock und requirements-worker.lock
```
