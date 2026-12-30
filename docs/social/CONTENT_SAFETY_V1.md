# Sicherheit von Inhalten V1 — Entwurf

Stand: 2026-12-30. Status: **DESIGN_ONLY**. Kein Rechtsrat. Vor einer Veröffentlichung prüfen Fachanwalt und Eigentümer.
Voraussetzung für Social, Videos, Spiele und offene Verkäufe.

## 1. Zustände

```
SUBMITTED -> CHECKING -> PUBLISHED
                      -> REVIEW -> PUBLISHED | RESTRICTED | REMOVED
PUBLISHED -> REVIEW                (Meldung oder eigener Hinweis)
RESTRICTED | REMOVED -> APPEAL -> PUBLISHED | RESTRICTED | REMOVED
```

Regeln:

- Fehlt eine Prüfung oder schlägt sie fehl, bleibt der Inhalt unveröffentlicht.
- Über einen Widerspruch entscheidet eine andere Person als zuvor.
- Jede Einschränkung hat Grund, Regel, Umfang, Dauer und Weg zum Widerspruch. Der Betroffene erhält sie im Klartext.
- Entscheidungen werden in `apps/audit` festgehalten, ohne den Inhalt zu kopieren.
- Eine KI darf sortieren und auf Prüfung setzen. Endgültig entfernen darf sie nicht.
- Ein Wechsel wird nur aus dem erwarteten Zustand angenommen; gleichzeitige Entscheidungen überschreiben sich nicht.

## 2. Bereiche

| Bereich | Erste Handlung | Ziel für die Prüfung (Vorschlag) |
|---|---|---|
| Darstellung sexuellen Missbrauchs von Kindern | sofort sperren, nicht weitergeben, zuständige Stelle melden | sofort |
| Gefahr für Leben oder Sicherheit | sperren, Behörde melden | sofort |
| Intime Aufnahmen ohne Einwilligung | sofort sperren | 24 Stunden |
| Schadsoftware, Betrug | sperren, Verkauf anhalten | 24 Stunden |
| Drohung, Belästigung, Nachahmung | nach Meldung prüfen | 48 Stunden |
| Urheberrecht | Meldung mit Angaben des Rechteinhabers, Gegendarstellung | 72 Stunden |
| Spam | drosseln | 72 Stunden |

Die Fristen sind Vorschläge und nur haltbar, wenn eine Person dafür eingeteilt ist. Ein Ein-Personen-Betrieb kann „sofort“ nachts nicht zusagen. Deshalb gilt am Anfang: Bilder und Verweise neuer Konten erscheinen erst nach Prüfung.

Mitarbeitende sehen Missbrauchsdarstellungen nicht zur Übung oder Sammlung. Wie solche Funde rechtssicher behandelt werden, muss ein Anwalt **vor** dem ersten Bild-Upload festlegen.

## 3. Schutz für Nutzer

Melden, Blockieren, Stummschalten, Kommentare begrenzen, privates Profil, Zielgruppe, Widerspruch, Wiederherstellung des Kontos. Alle Funktionen sind mit höchstens zwei Schritten vom Inhalt aus erreichbar.

## 4. Kinder und Jugendliche

- Profil privat, keine Kontaktaufnahme durch Fremde, keine Standortangabe, Kommentare nur von Gefolgten.
- Keine verhaltensbezogene Werbung, keine Auszahlung und kein Verkauf ohne Erziehungsberechtigte.
- Keine Belohnung für ununterbrochene Nutzung, keine Zufallskäufe.
- Altersprüfung so datensparsam wie möglich; ein Satz in den Bedingungen reicht nicht als Schutz.

Vorschlag für den Start: öffentliche Profile und Verkäufe erst ab 18 Jahren. Das senkt das Risiko, bis die Schutzfunktionen für Jüngere geprüft sind.

## 5. KI-Inhalte

- Jedes in VORNEQ erzeugte Werk trägt Herkunft: Werkzeug, Zeitpunkt, Anteil der KI.
- Künstliche Bilder, Stimmen und Videos sind für Betrachter sichtbar gekennzeichnet und maschinenlesbar markiert.
- Echte Personen werden nur mit nachgewiesener Einwilligung dargestellt oder nachgesprochen.

## 6. Pflichten in der EU und in Deutschland (Vorprüfung)

| Regel | Was gilt voraussichtlich | Schon für kleine Anbieter? |
|---|---|---|
| DSA Art. 16 bis 18 | Meldeweg, Begründung, Hinweis an Behörden bei Gefahr für Leben | ja, für jeden Hosting-Dienst |
| DSA Art. 20 bis 28 | internes Beschwerdesystem, Schutz Minderjähriger und weitere Pflichten für Plattformen | Ausnahme für Kleinst- und Kleinunternehmen, Art. 24 Abs. 3 bleibt |
| DSA Art. 30 bis 32 | Händler identifizieren, Informationen für Verbraucher | Ausnahme für Kleinst- und Kleinunternehmen (Art. 29) |
| KI-Verordnung Art. 50 | Hinweis auf KI, Kennzeichnung künstlicher Inhalte | gilt seit 2026-08-02; für ältere Systeme bei der maschinenlesbaren Markierung seit 2026-12-02 |
| BFSG | barrierefreie Dienste im elektronischen Geschäftsverkehr | Kleinstunternehmen mit Dienstleistungen ausgenommen; WCAG 2.2 AA bleibt trotzdem unser Ziel |
| PStTG / DAC7 | jährliche Meldung von Verkäufern | ja, wenn die Tätigkeit erfasst ist |
| ZAG | keine Annahme von Kundengeld ohne Erlaubnis | ja |
| DSGVO, Jugendmedienschutz, Urheberrecht | noch nicht im Einzelnen geprüft | offen |

**Befund, unabhängig von Social (belegt mit einem Versuch am 2026-12-30):** Die bestehende Bilderzeugung schreibt sichtbar „AI GENERATED“ in jedes Bild. `label_png` in `apps/ai_core/image_generation/storage.py` speichert das Bild dabei neu und **entfernt maschinenlesbare Angaben**: C2PA- und XMP-Daten des Anbieters waren danach verschwunden, VORNEQ setzt keine eigenen. Ob das Art. 50 Abs. 2 der KI-Verordnung verletzt und wen die Pflicht trifft (Anbieter des Modells oder VORNEQ), muss ein Anwalt klären. Technischer Vorschlag: eigene maschinenlesbare Angabe nach dem Neuspeichern schreiben, als eigener kleiner Patch. Markierungen im Bildinhalt selbst (Wasserzeichen) wurden nicht untersucht.

## 7. Messung

Zeit bis zur ersten Prüfung, Anteil geänderter Entscheidungen nach Widerspruch, falsche Sperren, Wiederholungstäter, offene Fälle. Es gibt noch keine Messwerte.

## 8. Entscheidungen des Eigentümers

1. Regeln für Inhalte und Mindestalter.
2. Benannte Person und Vertretung für Meldungen.
3. Anwaltliche Prüfung mit Budget.
4. Start mit Vorabprüfung neuer Konten.
5. Patch für die maschinenlesbare Kennzeichnung erzeugter Bilder.

## Quellen, gelesen am 2026-12-30

- DSA, Ausnahmen: https://crc.bg/en/rubrics/826/exclusion-of-micro-and-small-enterprises
- DSA Art. 18: https://bka.de/EN/OurTasks/Remit/CentralAgency/DigitalServicesAct/FAQS/FAQS_node.html
- Schutz Minderjähriger: https://merlin.obs.coe.int/article/10383, https://eur-lex.europa.eu/eli/C/2025/5519/oj
- KI-Verordnung Art. 50: https://www.morganlewis.com/blogs/sourcingatmorganlewis/2026/08/eu-ai-acts-transparency-rules-what-went-into-effect-on-2-august, https://www.paninnovation.com/en/blog/eu-ai-act-2026-what-changed/
- BFSG: https://www.frankfurt-main.ihk.de/recht/uebersicht-alle-rechtsthemen/barrierefreiheitsstaerkungsg-6282214
