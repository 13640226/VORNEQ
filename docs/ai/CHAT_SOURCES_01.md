# CHAT-SOURCES-01 – Quellen zuerst

## Anlass

`VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED=true` leitet jede allgemeine Frage direkt an das Modell. Die vorhandene
Quellensuche (Wikipedia, Zitat- und Zahlenprüfung) wird dabei nie gefragt. Allgemeine Antworten haben deshalb
immer das Etikett „Ohne Quellen“.

## Verhalten mit `VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED=true`

Standard: aus. Wirkt nur zusammen mit `VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED=true`.

| Fall | Ergebnis | Modellaufrufe |
| --- | --- | --- |
| Artikel über genau das gefragte Thema | geprüfte Antwort mit Quellen, als ein Ereignis | 1 |
| Keine passende Quelle, Suche gestört oder zu langsam | Antwort aus Modellwissen, Etikett „Ohne Quellen“, gestreamt | 1 |
| Schreiben, Übersetzen, Programmieren, lange Texte | keine Suche, wie bisher | 1 |
| Rückfragen („einfacher“, „ein Beispiel“, „er/sie“) ohne eigenen Suchtext | keine Suche, wie bisher | 1 |
| Quelle gefunden, aber Zahl oder Zitat nicht belegt | dieselbe Antwort ohne Quellen, Etikett „Ohne Quellen“ | 1 |
| Ungültiges Format, falscher Prüfstatus, Link in der Antwort | wird abgelehnt, wie bisher | 1 |

Die Entscheidung fällt vor dem Modellaufruf. Konto-Freigabe, Ledger, Quote, Recovery und Not-Aus liegen davor
und sind unverändert.

## Kostenlos prüfen

```
python manage.py ai_sources_check --sample
python manage.py ai_sources_check --question "Warum ist der Himmel blau?" --language de
```

Der Befehl sucht nur (kein Modell, kein Ledger, keine Datenbank) und funktioniert auch bei ausgeschaltetem Schalter.

## Datenschutz

Mit dem Schalter gehen Suchbegriffe an Wikipedia. Fragen mit erkannten personenbezogenen Daten werden nicht
gesucht. Protokolliert wird nur `ai_sources_first outcome=found|none|skipped|unavailable`, nie die Frage.

## Auswahl der Quelle (CHAT-SOURCES-02)

Der erste kostenlose Lauf in Staging (23.12.2026) fand 9 von 20 Quellen, einige davon zum falschen Thema
(Solarzelle: eine Armbanduhr, Gutenberg: eine Universität). Zehn Anfragen wurden abgewiesen, weil dem
User-Agent eine Kontaktadresse fehlte und Wikimedia solchen Programmen nur 10 Anfragen pro Minute erlaubt.

Seitdem gilt:

- Gesucht wird nur mit den Wörtern, die das Thema benennen („Solarzelle“ statt „Wie funktioniert eine Solarzelle?“).
- Eine Quelle zählt nur, wenn ihr Titel oder ihre ersten Wörter das Thema nennen. Eine Erwähnung reicht nicht.
- Gibt es den Artikel zum Thema selbst, wird nur er verwendet, nicht Namensvettern, Filme oder Listen.
- Bei zwei Themenwörtern müssen beide vorkommen. Sonst antwortet das Modell mit „Ohne Quellen“.
- Der User-Agent nennt die Projektadresse. Eine Abweisung heißt jetzt `rate_limited`.

## Artikel passt, erklärt die Frage aber nicht (CHAT-SOURCES-03)

„Warum gibt es Jahreszeiten?“ fand den richtigen Artikel. Die Erklärung (Neigung der Erdachse) steht dort aber
hinter dem übertragenen Ausschnitt. Die Antwort beschrieb deshalb nur, was die Quelle nicht sagt.
Das Modell entscheidet nun zuerst, ob der Ausschnitt die Frage beantwortet. Wenn nicht, antwortet es aus
Modellwissen und ohne Zitat. Der Server zeigt diese Antwort mit dem Etikett „Ohne Quellen“. Es bleibt bei einem
bezahlten Aufruf; die zusätzliche Anweisung ist Teil der Reservierung. Zitate werden unverändert geprüft.

## Wie- und Warum-Fragen (CHAT-SOURCES-04)

Production überträgt nur 500 Zeichen der Einleitung. Sie sagt, was eine Solarzelle ist, aber nicht, wie sie
funktioniert. Bei Wie- und Warum-Fragen lädt der Server deshalb den Text desselben Artikels (eine weitere kostenlose
Anfrage an denselben festen Host) und stellt den erklärenden Abschnitt vor die Einleitung, zusammen höchstens
1500 Zeichen. Die Überschrift muss eine Erklärung ankündigen („Funktionsprinzip“, „Entstehung“); gelesen wird vom Anfang des
Abschnitts, wörtlich und ohne Modell.
Findet sich kein klarer Abschnitt oder scheitert die Anfrage, bleibt es bei der Einleitung.

`ai_sources_check` zeigt den Anfang des gefundenen Abschnitts und zählt `WITH_PASSAGE`. Wird eine gefundene Quelle
nicht angezeigt, steht der Grund als festes Wort im Log (`ai_sources_first unsourced reason=…`).

## Grenzen

- Einzige Quelle ist der Einleitungstext von Wikipedia-Artikeln. „Mit Quelle“ heißt: Zitat gefunden und Zahlen
  geprüft, nicht: unabhängig bestätigt.
- Dauerhafte Antwort-Jobs (`VORNEQ_AI_CHAT_JOBS_ENABLED`, aus) nutzen weiter nur Modellwissen.
- Antworten mit Quellen erscheinen erst nach der Prüfung und kosten wegen des Quellentexts mehr Eingabe-Token.

## Zurück

Schalter entfernen und neu deployen. Keine Migration, keine Datenänderung.
