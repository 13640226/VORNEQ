# Forschungsprojekt V1 (K-01a): Entwurf

Stand: 2027-01-01, geprüft gegen main `7bdc47e4`. Der Eigentümer hat am 2027-01-01 die Vorschläge 1 bis 4 aus Abschnitt 13 angenommen und die Umsetzung von Teil 1 **nur lokal** erlaubt.
Teil 1 (Tabellen, Dienst, Löschung) liegt in PR #969. Teil 2 (Seiten) hat er am 2027-01-02 ebenfalls nur lokal erlaubt (`OWNER-AUTH-K01A-PART2-LOCAL-20270102`) und liegt in PR #970. Teil 3 (Export) (`OWNER-AUTH-K01A-PART3-LOCAL-20270102`) liegt in PR #971.
Push, PR, Merge, das Einschalten und jede Migration auf Staging oder Production brauchen eigene Freigaben.

## 1. Ziel

Eine Person sammelt an einer Stelle, was zu einer Frage gehört: eigene Dokumente, Notizen und Chats. Später verbindet sie Aussagen mit Textstellen und erzeugt daraus einen Bericht.

| Stufe | Ergebnis für die Person | Dieses Dokument |
|---|---|---|
| **K-01a** | Projekt mit Frage, Sammlung und Export | vollständig |
| **K-01b** | Aussagen, belegte Textstellen, Widersprüche | Datenmodell und Regeln |
| **K-01c** | Bericht, der sich aus demselben Stand gleich erzeugen lässt | Regeln |

Nicht in V1: Teilen, öffentliche Projekte, neue Uploads, Aufrufe an KI-Anbieter, automatische Bewertung von Aussagen.

## 2. Bestand

| Baustein | Zustand in main | Folge |
|---|---|---|
| `apps/documents` | Text, Eigentümer über `Identity`, Rollen, Lösch-Ablauf; **veränderlich, ohne Versionen** | verweisen, nicht kopieren; zitierte Stellen müssen festgehalten werden |
| `apps/notes` | privat, veränderlich | wie Dokumente |
| `AIConversation` | genau ein Nutzer, Papierkorb 30 Tage | verweisen; Nachrichten bleiben dort |
| `AIMessage.citations` | geprüfte Felder, höchstens fünf Quellen mit Textstellen | Quelle für K-01b |
| Anhänge im Chat | extrahierter Text mit SHA-256, unveränderlich | über den Chat erreichbar |
| `apps/evidence`, `apps/graph` | Aussagen und Belege ohne Eigentümer und Sichtbarkeit | **nicht für private Inhalte verwenden**, siehe Entscheidung 1 |
| `apps/search` | öffentliche Suche; Dokumente haben einen eigenen, rechtegebundenen Adapter | private Projekte nicht einbinden |
| `apps/core/account_deletion.py` | löscht jede Domäne einzeln | muss Projekte ausdrücklich einschließen |

## 3. Entscheidungen

**1. Private Aussagen stehen nicht in `evidence.Claim`.** Die Ansichten in `apps/graph/views.py` geben jede Aussage an jede angemeldete Person aus, die ihre ID kennt. Belege sind unveränderlich und mit `PROTECT` verknüpft, lassen sich also bei einer Kontolöschung nicht entfernen. Beides passt zu öffentlichem Wissen, nicht zu privater Forschung. Veröffentlichen wäre später ein eigener Schritt, der bewusst eine Kopie in `evidence` anlegt.

**2. Eine neue App `apps/research`.** Dokumente, Notizen und Chats behalten ihre Daten und Rechte. Ein Feld `project` in drei fremden Tabellen würde drei Domänen ändern und nur ein Projekt je Dokument erlauben.

**3. Ein Verweis gibt kein Recht.** Bei jeder Anzeige entscheidet der Dienst der Ursprungs-App.

**4. V1 verweist nur auf eigene Objekte.** Bei geteilten Dokumenten müsste ein späterer Entzug auch Zitate im Projekt sperren. Das wird erst mit dem Teilen entschieden.

**5. Textstellen werden festgehalten.** Weil Dokumente veränderlich sind, speichert K-01b die zitierte Stelle mit Prüfsumme und zeigt an, ob das Original sich seitdem geändert hat.

## 4. Datenmodell

### K-01a

**`ResearchProject`**

| Feld | Regel |
|---|---|
| `id` | UUID |
| `owner_identity` | `core.Identity`, `PROTECT`, wie bei Dokumenten |
| `title` | 1 bis 200 Zeichen |
| `question` | bis 2000 Zeichen, darf leer sein |
| `revision` | Zahl, steigt bei jeder Änderung von Projekt oder Sammlung |
| `deleted_at` | leer oder Zeitpunkt des Papierkorbs |
| `created_at`, `updated_at` | |

Index: `owner_identity, deleted_at, updated_at`.

**`ProjectItem`**

| Feld | Regel |
|---|---|
| `id` | UUID |
| `project` | `CASCADE` |
| `kind` | `document`, `note`, `conversation`; per Datenbankregel begrenzt |
| `object_id` | ID im Ursprung, als Text |
| `comment` | bis 500 Zeichen: Warum gehört das hierher? |
| `added_at` | |

Eindeutig: `project, kind, object_id`. Kein `GenericForeignKey` und keine Kopie des Titels: Ein gelöschtes Objekt soll keinen Titel im Projekt zurücklassen.

### K-01b (erst nach Abnahme von K-01a)

**`Excerpt`**, unveränderliche Textstelle: `project`, `origin_kind` (`document`, `note`, `chat_source`, `attachment`, `manual`), `origin_id`, `locator`, `title`, `url` (nur `https`), `quote` (bis 2000 Zeichen), `quote_sha256`, `origin_sha256` des ganzen Textes zum Zeitpunkt des Festhaltens, `captured_at`.

**`Statement`**: `project`, `text` (bis 1000 Zeichen), `is_hypothesis`, `origin` (`user`, `ai`), `origin_message_id`, `position`.

**`StatementLink`**: `statement`, `excerpt`, `relation` (`supports`, `contradicts`, `contextualizes`, `unclear`, dieselben Wörter wie in `EvidenceRelation`), `statement_sha256`, `note`. Eindeutig: `statement, excerpt`. Ändert jemand den Text der Aussage, passt die Prüfsumme nicht mehr, und die Verknüpfung gilt als „erneut prüfen“.

## 5. Kennzeichnung (K-01b)

Herkunft und Beleg sind zwei getrennte Angaben. Eine KI-Aussage kann belegt sein und bleibt trotzdem eine KI-Aussage. Kein Nutzer und keine KI setzt ein Kennzeichen von Hand, außer „Hypothese“.

| Kennzeichen | Gilt für | Grundlage |
|---|---|---|
| `VERIFIED_SOURCE` | Textstelle | Der Server hat die Stelle wörtlich im eigenen Original gefunden oder aus einer gespeicherten Chat-Quelle übernommen |
| `USER_PROVIDED` | Textstelle oder Aussage | von Hand eingegeben, nicht geprüft |
| `AI_GENERATED` | Aussage | aus einer Chat-Antwort übernommen |
| `HYPOTHESIS` | Aussage | von der Person so markiert; Belege ändern das nicht |
| `SUPPORTED_INFERENCE` | Aussage | mindestens eine gültige stützende `VERIFIED_SOURCE`, keine widersprechende |
| `CONTRADICTED` | Aussage | mindestens eine gültige widersprechende Stelle |
| `UNVERIFIED` | Aussage | alles andere |
| `UNKNOWN` | Textstelle | Original nicht mehr erreichbar |

`VERIFIED_SOURCE` heißt: **Die Stelle steht so in der Quelle.** Es heißt nicht, dass die Aussage stimmt. Die Oberfläche schreibt deshalb „Zitat geprüft“ und nicht „Verifiziert“.

Eine Chat-Quelle wird nur über Nachricht und Quellen-ID übernommen. Der Server liest sie selbst; Text aus dem Browser gilt nie als Quelle.

## 6. Zugriff

| | Eigentümer | andere angemeldete Person | nicht angemeldet | Team in der Verwaltung |
|---|---|---|---|---|
| Projekt lesen, ändern, exportieren | ja | 404 | Anmeldung | nicht in der Verwaltung registriert |
| Objekt hinzufügen | nur eigene, aktive Objekte | – | – | – |
| Inhalt eines Objekts sehen | entscheidet die Ursprungs-App | – | – | – |

- Jede Abfrage enthält den Eigentümer. Fremde, gelöschte und erfundene IDs antworten gleich.
- Das gilt auch beim Hinzufügen: „nicht gefunden“, ohne Hinweis, dass es das Objekt bei jemand anderem gibt.
- Der Eigentümer wird mit dem vorhandenen `IdentityResolver` bestimmt, der ohne aktive Identität ablehnt.
- Ändern nur per POST mit CSRF. Alle Antworten mit `Cache-Control: no-store`.
- Protokolle enthalten IDs und Codes, nie Titel, Fragen oder Zitate.

## 7. Ablauf und Löschen

| Ereignis | Wirkung |
|---|---|
| Objekt wird im Ursprung gelöscht oder deaktiviert | Eintrag bleibt als „nicht mehr verfügbar“, ohne Titel; lässt sich entfernen |
| Eintrag wird entfernt | nur der Verweis verschwindet |
| Projekt wird gelöscht | 30 Tage Papierkorb wie beim Chat, danach endgültig; **Dokumente, Notizen und Chats bleiben** |
| Person löscht ein Projekt im Papierkorb endgültig | sofort weg, nur nach ausdrücklicher Bestätigung und mit passender `revision`; der Platz wird frei, die Originale bleiben |
| Konto wird gelöscht | Projekte werden mit `erase_account` vollständig entfernt |
| Konto wurde mit einem älteren Release gelöscht, das Projekte nicht kannte | `privacy_purge` entfernt die Reste in der nächsten Nacht (`research_leftovers`), aber nur Projekte, die seit der Löschung niemand geändert hat |
| Gelöschtes Konto wird wieder aktiviert und später ohne Löschantrag geschlossen | neue Projekte und alte, an denen die Person weitergearbeitet hat, bleiben wie bei jedem geschlossenen Konto; ein geändertes altes Projekt behält dabei auch seinen früheren Inhalt |
| Zur Identität gehört kein Konto mehr | Projekte kommen in den Papierkorb und nach 30 Tagen endgültig weg (`research_without_owner`); war es ein Versehen, lassen sie sich wiederherstellen |
| Wiederherstellen und endgültiges Löschen zur selben Zeit | wer zuerst sperrt, gewinnt; das Projekt ist danach ganz da oder ganz weg |
| Dokument steht unter `RetentionHold` | das Projekt ist nicht betroffen, das Dokument bleibt geschützt |

**Audit (AR-12).** Jedes Löschen eines Projekts schreibt ein Ereignis `research.project.deleted` in das vorhandene `AuditEvent`, in derselben Transaktion. Scheitert das Ereignis, bleibt das Projekt; wird das Löschen zurückgerollt, gibt es kein Ereignis. Gespeichert werden Projekt-ID, Ereignis-ID, Zeit in UTC, `permanent`, ein fester Grund und das Ergebnis. Nicht gespeichert werden Titel, Frage, Kommentare, verknüpfte Objekte, Konto, Identität, Name und E-Mail.

| Grund | Auslöser | `permanent` |
|---|---|---|
| `OWNER_TRASHED` | Person legt das Projekt in den Papierkorb | nein |
| `OWNER_ERASED` | Person löscht es aus dem Papierkorb endgültig | ja |
| `TRASH_EXPIRED` | `privacy_purge`, Papierkorb abgelaufen | ja |
| `ACCOUNT_ERASED` | endgültige Kontolöschung | ja |
| `ACCOUNT_LEFTOVER` | `privacy_purge`, Rest eines gelöschten Kontos | ja |
| `ACCOUNT_MISSING` | `privacy_purge`, zur Identität gehört kein Konto mehr | nein |

**Aufbewahrung:** 90 Tage ab dem Ereignis, wie bei Anmeldeprotokollen; danach löscht `privacy_purge` es endgültig (`research_audit_events`), entsprechend ADR-015, Abschnitt B.4. Das gilt nur für diese Ereignisse; alle anderen Arten lehnt `expire_audit_events` ab. Sicherungen enthalten sie, bis sie ablaufen. Läuft der Cron Job nicht, endet auch nichts.

**Zugriff:** In der Anwendung kann niemand diese Ereignisse lesen, auch nicht in der Administration. Zugang hat nur, wer direkt auf die Datenbank zugreifen darf. Eine Ansicht oder ein Export braucht eine eigene Freigabe.

Abgelehnte oder gescheiterte Versuche stehen nicht im Audit. Ein gescheiterter nächtlicher Schritt steht im Protokoll des Cron Jobs.

Festgehaltene Zitate (K-01b) sind Kopien. Wird das Original gelöscht, bleibt das Zitat im Projekt, bis Zitat oder Projekt gelöscht werden. Darauf weist die Oberfläche beim Festhalten und beim Löschen des Originals hin. Ob das gewollt ist, entscheidet der Eigentümer (Abschnitt 13).

**Die Löschung bei Kontoschließung und der endgültige Papierkorb gehören in denselben PR wie die Tabellen.** Sonst blieben Daten gelöschter Konten zurück.

## 8. Dienste

`ResearchService` ist der einzige Schreibweg. Ansichten und Kommandos greifen nicht direkt auf die Tabellen zu.

| Aufruf | Wichtigste Regel |
|---|---|
| `create`, `rename` | Grenzen prüfen |
| `add_item`, `remove_item`, `comment_item` | Projektzeile sperren, dann Anzahl prüfen |
| `delete`, `restore`, `erase`, `purge` | Papierkorb; `erase` nur aus dem Papierkorb |
| `overview` | Einträge mit ihrem heutigen Zustand |
| `export` | vollständig oder gar nicht |

Jede Änderung trägt die gelesene `revision`. Passt sie nicht mehr, antwortet der Server mit 409 und zeigt den jetzigen Stand, statt eine Änderung aus einem anderen Fenster zu überschreiben. Formulare behalten dabei die Eingabe. Knöpfe ohne Formular führen stattdessen mit derselben Meldung zurück auf die Seite, damit keine Adresse entsteht, die nur POST kennt.

Zugriff auf fremde Domänen nur über deren Dienste: `DocumentService`, `NoteService`, `conversations.repository`. Für die Übersicht brauchen diese je eine Sammelabfrage „diese IDs, soweit sie mir gehören“, sonst entsteht eine Abfrage je Eintrag.

**Vorgeschlagene Grenzen:** 100 Projekte je Person, 200 Einträge je Projekt; in K-01b 500 Zitate und 300 Aussagen. Die Werte sind Annahmen und stehen in den Einstellungen.

## 9. Seiten

| Route | Seite |
|---|---|
| `research/` | Liste |
| `research/new/`, `research/<id>/edit/` | Projekt erstellen, bearbeiten |
| `research/trash/` | Papierkorb |
| `research/<id>/erase/` | endgültig löschen, mit eigener Rückfrage |
| `research/<id>/` | Projekt |
| `research/<id>/add/` | eigene Dokumente, Notizen, Chats auswählen |
| `research/<id>/items/<id>/` | Kommentar |
| `…/delete/`, `…/restore/`, `…/remove/` | nur POST |
| `research/<id>/export/` | Export wählen und herunterladen |

```
Wirkt Musik auf die Konzentration?                       [Exportieren]
Frage: Verbessert leise Musik das Lesen langer Texte?    [Bearbeiten]
──────────────────────────────────────────────────────────────────────
Sammlung (4)                                             [Hinzufügen]
  Dokument   Notizen zur Studie A          „Hauptquelle“      Öffnen  ⋯
  Notiz      Offene Fragen                                    Öffnen  ⋯
  Chat       Musik und Arbeitsgedächtnis                      Öffnen  ⋯
  Dokument   Nicht mehr verfügbar                             Entfernen
──────────────────────────────────────────────────────────────────────
Aussagen und Belege: ab K-01b
```

- Leeres Projekt: ein Satz, was hineingehört, und der Knopf „Hinzufügen“.
- Zustände stehen als Text, nie nur als Farbe oder Symbol.
- Persisch von rechts nach links, Deutsch und Englisch von links nach rechts. Titel in anderer Schrift erhalten `dir="auto"`.
- Alles ist mit der Tastatur erreichbar und ohne JavaScript nutzbar.
- „Aussagen und Belege“ erscheint erst, wenn es funktioniert. Keine Knöpfe ohne Funktion.

Anmeldung an der Plattform über `vorneq_app.py`, aber nur bei `VORNEQ_RESEARCH_ENABLED=True`. Standard ist aus; dann gibt es weder Route noch Menüpunkt. Vorbild ist `apps/music_studio`.

## 10. Export

Der Eigentümer hat am 2027-01-02 den Umfang erweitert (`OWNER-AUTH-K01A-PART3-LOCAL-20270102`): Auf Wunsch enthält der Export auch die Texte der verknüpften Dokumente, Notizen und Chats.

| Form | Zweck |
|---|---|
| **JSON**, Kennung `vorneq.research/1` | exakt, für andere Programme, in jeder Sprache gleich |
| **Markdown** | zum Lesen, in der Sprache der Seite; fremder Text ist maskiert |

**Enthalten:** Projekt (ID, Titel, Frage, Revision, Zeiten), Einträge (Art, ID, heutiger Titel, Kommentar, Zeiten), auf Wunsch die Texte. Bei Chats: Rolle, Text, ob die Antwort vollständig ist, und die gespeicherten Quellen mit Titel, Adresse, Herausgeber und Zitat. Quellen gelten als **nicht geprüft**, KI-Antworten sind als solche beschriftet.

**Nicht enthalten:** Namen und IDs von Personen, Modell, Anfrage- und Abrechnungsnummern, Fehlercodes, interne Felder der Quellen. Angehängte Dateien fehlen ebenfalls; ihre Zahl steht dabei. Geheimnisse, die jemand selbst in einen Text geschrieben hat, erkennt der Export nicht; die Seite weist darauf hin.

**Regeln**

- Jedes Objekt wird beim Export noch einmal über seine Ursprungs-App geprüft. Was fehlt, fremd oder nur geteilt ist, erscheint als „nicht mehr verfügbar“ ohne Titel und Text.
- Texte von Chats gibt es nur, wenn die Person Chats zurzeit öffnen darf. Sonst sagt die Datei, dass sie fehlen.
- Nur POST mit CSRF-Prüfung. Das Projekt ist währenddessen gesperrt, und je Person läuft ein Export zur selben Zeit.
- Grenzen: 5 MiB und 10 000 Nachrichten. Große Texte werden abgelehnt, bevor sie geladen sind. Es gibt nie eine unvollständige Datei.
- Die Datei wird nicht gespeichert und nicht protokolliert. Das Lesen eines Dokumententextes steht im Verlauf des Dokuments (`research_export_v1`), gilt aber nicht als „zuletzt geöffnet“.
- Gleicher Stand ergibt dieselben Bytes. Die SHA-256 steht im Kopf der Antwort, ihre ersten zwölf Zeichen im Dateinamen.
- In Markdown bleibt jeder fremde Text nur Text: kein HTML, keine Bilder, keine versteckten Ziele. Nur gewöhnliche `https`-Adressen werden zu Links, die ihr Ziel vollständig zeigen.

Gemessen auf PostgreSQL 16 mit 100 Dokumenten und 100 Chats (4000 Nachrichten): 4,2 MiB JSON in 0,3 s mit 18 MiB Speicher, 3,8 MiB Markdown in 0,7 s mit 29 MiB.

K-01c baut darauf auf: Ein Bericht ist ein gespeicherter Export mit Revision und Prüfsumme. Jeder Satz mit Beleg nennt Zitat und Quelle, jeder ohne Beleg sein Kennzeichen.

## 11. Bedrohungen und Abnahmetests

| Bedrohung | Schutz |
|---|---|
| Fremdes Projekt über eine erratene ID | Eigentümer in jeder Abfrage, 404 |
| Fremdes Objekt als Eintrag untergeschoben | Prüfung im Ursprung beim Hinzufügen **und** bei jeder Anzeige |
| Titel gelöschter Objekte bleiben sichtbar | keine Kopie des Titels |
| Erfundenes Zitat als geprüft | Server sucht die Stelle selbst im Original |
| KI-Text gilt als Tatsache | Herkunft bleibt dauerhaft, Kennzeichen wird abgeleitet |
| Anweisungen in Dokumenten steuern die KI | V1 ruft keine KI auf; später sind Zitate Daten, nie Anweisungen |
| Schadcode in Titel oder Adresse | Ausgabe maskiert, nur `https` |
| Übergroße Projekte | Grenzen unter Sperre |
| Reste nach Kontolöschung | Löschung im selben PR, Test zählt alle Tabellen der App |

**Abnahme K-01a**

| Nr. | Fall | Erwartet |
|---|---|---|
| R-01 | Projekt anlegen, umbenennen, öffnen | funktioniert in drei Sprachen |
| R-02 | Fremde, gelöschte, erfundene ID auf jeder Route | dieselbe 404 |
| R-03 | nicht angemeldet, ohne Identität, inaktive Identität | abgelehnt |
| R-04 | eigenes Dokument, Notiz, Chat hinzufügen | erscheint mit heutigem Titel |
| R-05 | fremdes oder nur geteiltes Objekt hinzufügen | „nicht gefunden“ |
| R-06 | unbekannte Art, falsche ID-Form | abgelehnt, auch direkt in der Datenbank |
| R-07 | dasselbe Objekt zweimal | ein Eintrag; ein abweichender Kommentar wird abgelehnt und nicht verschluckt |
| R-08 | zwei Verbindungen fügen den letzten freien Eintrag hinzu (PostgreSQL) | genau einer gelingt |
| R-09 | veraltete `revision` | 409, nichts überschrieben |
| R-10 | Dokument danach deaktiviert, Notiz gelöscht, Chat im Papierkorb | „nicht mehr verfügbar“, kein Titel in Seite oder Export |
| R-11 | Projekt löschen, wiederherstellen, endgültig löschen | verknüpfte Objekte unverändert |
| R-12 | Konto löschen | keine Zeile der App bleibt |
| R-13 | zwei Exporte desselben Stands | gleiche Bytes, gleiche Prüfsumme |
| R-14 | Titel mit HTML, Markdown, Steuerzeichen, RTL-Zeichen | nur Text |
| R-15 | Export über der Grenze | Fehler, keine Teildatei |
| R-16 | Schalter aus | keine Route, kein Menüpunkt |
| R-17 | GET auf ändernde Routen, fehlendes CSRF | abgelehnt |
| R-18 | 200 Einträge anzeigen | feste Zahl von Abfragen |
| R-19 | Protokolle bei Erfolg und Fehler | keine Inhalte |
| R-20 | Tastatur, Bildschirmleser, WCAG 2.2 AA mit axe | ohne schwere Befunde |
| R-21 | Migration vor und zurück, alter Code mit neuen Tabellen | funktioniert |
| R-22 | neuer Code ohne Tabellen | Konto wird vollständig gelöscht, das Fehlen wird gemeldet |
| R-23 | anderer Datenbankfehler beim Löschen eines Kontos | nichts wird gelöscht, Fehler wird gemeldet |
| R-24 | Reste eines mit altem Code gelöschten Kontos | verschwinden; Projekte aller anderen Konten bleiben |
| R-25 | Identität ohne Konto | Papierkorb, nach 30 Tagen weg; nach einem Versehen wiederherstellbar |
| R-26 | Wiederherstellen gegen endgültiges Löschen, beide Reihenfolgen (PostgreSQL) | ganz da oder ganz weg |
| R-27 | endgültig löschen: ohne Bestätigung, veraltet, nicht im Papierkorb, fremd, ohne CSRF | nichts geschieht |
| R-28 | endgültig löschen gleichzeitig mit Wiederherstellen oder dem nächtlichen Lauf (PostgreSQL) | ganz da oder ganz weg, Originale unverändert |
| R-29 | jede Art zu löschen | genau ein Ereignis mit eigenem Grund, ohne Inhalte |
| R-30 | Ereignis scheitert, Löschen wird zurückgerollt, zwei Läufe zugleich | beides oder nichts, nie doppelt |
| R-31 | Ereignisse älter als 90 Tage | werden gelöscht; jüngere und alle anderen Arten bleiben |

**Zusätzlich für K-01b:** Zitat nicht im Original; Original danach geändert; Aussage nach dem Verknüpfen geändert; Chat-Quelle aus fremder oder unfertiger Nachricht; Aussage mit stützender und widersprechender Stelle; Hypothese mit Beleg bleibt Hypothese; Versuch, ein Kennzeichen direkt zu setzen.

## 12. Umsetzung

| PR | Inhalt | Für Nutzer sichtbar |
|---|---|---|
| 1 | App, zwei Tabellen, Dienst, Löschung, Papierkorb, Tests | nein |
| 2 | Seiten hinter dem Schalter, drei Sprachen | nur mit Schalter |
| 3 | Export | nur mit Schalter |

K-01b und K-01c folgen nach Abnahme, jeweils mit eigener Freigabe.

Die Migration legt nur neue Tabellen an. Alter Code arbeitet weiter; zurück heißt Schalter aus.

**Reihenfolge beim Ausliefern:** Web, dann Migration, dann Cron Job, zuerst auf Staging. Die Migration läuft in der Render-Shell, und die kennt sie erst nach dem Deploy; Schritte und Befehle stehen in `docs/runbooks/production-migrations-shell.md`. Der Cron Job wird nicht von `deploy.yml` aktualisiert (`docs/OPERATIONS_STATE.md`). Zwischen Deploy und Migration fehlen die Tabellen. Dann scheitert in der Django-Verwaltung das Löschen einer Identity mit Fehler 500, gelöscht wird nichts. Die Kontolöschung arbeitet weiter: Ohne Tabelle gibt es kein Projekt. `privacy_purge` meldet dann `research_tables=missing`, und `/health/` zeigt es im Feld `schema_all_apps`, antwortet aber weiter mit 200. Jeder andere Datenbankfehler bricht die Löschung eines Kontos weiterhin ab.

**Erledigt:** `research.0001_initial` ist seit 2027-01-02 auf Staging und Production angewendet, der Cron Job ist neu gebaut, und beide Umgebungen melden `schema_all_apps: ok`. Teil 2 und 3 bringen keine weitere Migration mit.

Gemessen am 2027-01-02 auf einer Wegwerf-Datenbank (PostgreSQL 16), neuer Code:

| | mit Tabellen | ohne Tabellen |
|---|---|---|
| Startseite, Dokumente, Notizen | 200 | 200 |
| `research/`, Schalter aus | 404 | 404 |
| `research/`, Schalter an | 200 | **500** |
| `/health/`: Status und `status` | 200, `ok` | **200, `ok`** |
| `/health/`: Feld `schema_all_apps` | `ok` | **`missing_table`** |

**Ein `/health/` mit 200 beweist also nicht, dass das Schema vollständig ist.** Vor und nach jedem Deploy muss `schema_all_apps` gelesen werden und `ok` sein. Auch das ist eine Selbstauskunft der Anwendung und kein unabhängiger Nachweis.

Das Schema-Gate aus #968 erfasst die Tabellen ohne Änderung, falls es bis dahin aktiv ist.

**Text der beantragten Ausnahme:** Die Ausnahme vom Architecture Freeze gilt nur für die App `apps/research` mit den Tabellen `ResearchProject` und `ProjectItem`, ihre Routen hinter `VORNEQ_RESEARCH_ENABLED`, die nötigen Sammelabfragen in Dokumenten, Notizen und Chats sowie die Löschung bei Kontoschließung. Sie endet mit der Abnahme von K-01a. Sie erlaubt keine Migration auf Staging oder Production, kein Einschalten, keine KI-Aufrufe und keine Veröffentlichung.

## 13. Entscheidungen des Eigentümers

| Nr. | Frage | Vorschlag, 1 bis 4 angenommen |
|---|---|---|
| 1 | Ausnahme vom Freeze wie in Abschnitt 12? | ja |
| 2 | Name für Nutzer | „Forschung“, „Research“, «پژوهش» |
| 3 | Bleiben Zitate, wenn das Original gelöscht wird? | ja, mit Hinweis; bei Kontolöschung immer weg |
| 4 | Papierkorb 30 Tage wie beim Chat? | ja |
| 5 | Grenzen aus Abschnitt 8 | als Startwert |

## 14. Beobachtung außerhalb dieses Entwurfs

`apps/graph/views.py` zeigt jeder angemeldeten Person mit bekannter ID jede Aussage samt Verlauf. `demo_dashboard` nennt zusätzlich Benutzernamen und Reputationswerte der Beteiligten. Aussagen legt im Code zurzeit nur das Kommando `create_demo_scenario` an, und IDs sind zufällig. Vor einer offenen Registrierung oder einer Oberfläche für Aussagen sollte das geprüft werden.
