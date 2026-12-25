# MEMORY-01 - Sicheres Langzeitgedaechtnis (Grundlage)

Status: IMPLEMENTATION (Draft-PR), Feature-Flags standardmaessig AUS.
Keine Migration auf Staging/Production, kein Deploy, keine bezahlten Aufrufe.

## Umfang dieses PR

| Bereich | Stand |
|---|---|
| Modelle `MemoryRecord`, `MemoryConsent`, Migration `memory.0001` | umgesetzt |
| Persistente, versionierte Einwilligung (NOT_GRANTED / GRANTED / REVOKED) | umgesetzt |
| Service-Schicht (Create/Get/List/Update/Soft-Delete/Permanent-Delete/Delete-All/Export/Purge) | umgesetzt |
| Lexikalische Suche FA/DE/EN (portabel SQLite/PostgreSQL) | umgesetzt |
| JSON-API `/api/memory/v1/` | umgesetzt |
| Kontext-Adapter `apps/memory/context.py` | umgesetzt |
| Verdrahtung in den Chat-Pfad inkl. Input-Token-Reservierung | umgesetzt (MEMORY-01B, siehe unten), Flag AUS |
| Seite `/memory/` (FA/DE/EN, RTL) | umgesetzt (MEMORY-02, siehe unten), Flag AUS |
| Mock-Embedding-Schnittstelle (nicht semantisch) | umgesetzt |

## Architekturentscheidungen

* **Eigene App `apps.memory`**, keine Aenderung an `ai_core`-Modellen oder am AI-Ledger.
* **Audit**: vorhandenes append-only `apps.audit.AuditEvent` mit festen Schemas
  (`memory.*`). Audit-Zeilen enthalten Benutzer-ID und Record-UUID (personenbezogene
  Kennungen, nicht anonym), niemals Inhalt, Tags, Suchanfragen oder Quellreferenzen.
  Audit wird in **derselben Transaktion** wie die Datenaenderung geschrieben; schlaegt es
  fehl, wird die Aenderung zurueckgerollt. Fehlgeschlagene fremde Zugriffe werden nicht
  auditiert (404 ohne Unterscheidung, wie bei Conversations). Eine eigene Audit-Retention
  ist eine offene Folgeentscheidung (AuditEvent ist derzeit unbegrenzt append-only).
* **Admin**: Memory-Modelle sind nicht im Django-Admin registriert (gleiche Politik wie
  `AIConversation`). Es gibt keinen Admin-Pfad an der Service-Validierung vorbei.
  Ein ausnahmsweiser, auditierter Staff-Zugriff ist nicht vorgesehen.
* **Nebenlaeufigkeit**: jede Schreiboperation sperrt zuerst die `MemoryConsent`-Zeile
  des Eigentuemers (`SELECT ... FOR UPDATE`). Quota, Deduplizierung und Consent sind
  dadurch pro Eigentuemer serialisiert. SQLite: Konflikte (`OperationalError`) werden
  begrenzt wiederholt (3 Versuche) und sonst als `memory_busy` (HTTP 503) gemeldet.
* **Quota**: Anzahl und Bytes (Inhalt + Tags + Quellreferenz) **einschliesslich Papierkorb**;
  Soft-Delete gibt keinen Platz frei, nur endgueltiges Loeschen.
* **Deduplizierung**: zwei partielle Unique-Constraints (User-Scope pro Eigentuemer,
  Conversation-Scope pro Eigentuemer+Conversation), nur fuer nicht geloeschte Zeilen.
  Verschiedene Scopes blockieren sich nicht. Abgelaufene Zeilen werden beim Schreiben
  entfernt; Papierkorb blockiert nicht. Eine Verletzung wird per Abfrage geprueft,
  nicht am Fehlertext.
* **Einwilligung widerrufen**: blockiert Erstellen, Inhaltsaenderung, Suche und Chat-Kontext.
  Verwalten, Exportieren und Loeschen der eigenen Daten bleiben moeglich.
* **Scopes**: `user`, `conversation`. `project`/`organization` werden mit
  `scope_not_available` abgelehnt, bis eine echte Architektur existiert.

## Loeschung und Retention

* Permanent Delete entfernt die Zeile (Inhalt, Tags, Quellreferenz, Suchtext).
  Es gibt in MEMORY-01 keinen Suchindex, keine Embeddings, keinen Cache und keine Jobs,
  die Kopien halten.
* `manage.py memory_purge` entfernt abgelaufene Eintraege und Papierkorb nach
  30 Tagen (konfigurierbar). Laeuft unabhaengig von Feature-Flags. Seit PRIV-03 auch ein Schritt von `privacy_purge` (täglicher Cron Job).
* Loeschen aus der aktiven Datenbank ist **keine** sofortige Loeschung aus Backups,
  WAL oder Speichermedien. Eine Backup-Retention-Richtlinie ist separat zu dokumentieren.

## Feature-Flags (nur exakt `"true"`)

`VORNEQ_MEMORY_ENABLED` -> `VORNEQ_MEMORY_RETRIEVAL_ENABLED` -> `VORNEQ_MEMORY_CONTEXT_ENABLED`.
`VORNEQ_MEMORY_AUTO_CAPTURE_ENABLED` ist reserviert und fest `False`.
`VORNEQ_MEMORY_EMBEDDING_PROVIDER` erlaubt nur `mock`.
Flag AUS: API liefert 404; der Kontext-Adapter fuehrt keine Datenbankabfrage aus.

## Prompt-Injection

Gedaechtnisinhalte sind nicht vertrauenswuerdige Daten. Der Adapter liefert nur
Datenobjekte (`type: untrusted_user_memory`), keine System-/Developer-Anweisungen,
filtert ueber `ai_core.sanitization.screen_and_redact` und ist budgetiert. Keine Entscheidung
ueber Tools, Netzwerk, Provider, Budget oder Berechtigungen liest Gedaechtnisinhalt.
Ein absoluter Schutz gegen Prompt-Injection auf Modellebene wird nicht behauptet.

## Chat-Kontext (MEMORY-01B)

Einziger Einstieg ist `apps/ai_core/conversations/context.py::request_turns`. Alle drei
Antwortwege nutzen ihn: normale Nachricht, Streaming und Chat-Job (dort zaehlt der
Eigentuemer des Jobs).

* **Auswahl** (hoechstens 5 Notizen, zusammen 1500 Zeichen): zuerst bis zu 3 Notizen mit
  Wichtigkeit ab 8, auch ohne Worttreffer, danach lexikalische Treffer. Grund: Eine
  Vorliebe wie "kurz antworten" teilt kein Wort mit der Frage und wuerde sonst nie gefunden.
* **Transport**: Die Notizen laufen im vorhandenen Argument `prior_turns` mit der
  reservierten Rolle `user_memory` und werden beim Aufbau der Anfrage ein eigenes Feld
  (`apps/ai_core/memory_payload.py`). Ledger-Reservierung und gesendete Anfrage nutzen
  dieselben Funktionen; Notizen werden also immer mit reserviert.
* **Rang**: Die Notizen stehen in der Benutzernachricht, nie in den festen Anweisungen. Sie
  sind keine Belege: Zitate und Zahlen werden weiter nur gegen die aktuellen Quellen geprueft.
  In die Websuche und in den belegten Weg fuer offizielle VORNEQ-Inhalte gehen sie nicht ein.
* **Kontextbudget**: Mit konfigurierter Modell-Policy wird die Groesse der Notizen vom
  Verlaufsbudget abgezogen. Passen sie nicht, laeuft der Chat ohne sie weiter.
* **Fehler**: Ist das Gedaechtnis nicht lesbar, laeuft der Chat ohne Notizen weiter. Protokolliert
  werden nur Anzahl oder Fehlerart, nie Inhalte.
* **Production-Pilot**: Er verlangt einen leeren Verlauf und lehnt auch Anfragen mit Notizen ab.

Offen: Ob ein Modell die Vorlieben gut befolgt, ist nicht gemessen. Das braucht einen getrennt
freigegebenen Staging-Test. Der Chat zeigt noch nicht, welche Notizen genutzt wurden.

## Seite "KI-Gedaechtnis" (MEMORY-02)

`/<sprache>/memory/` (`apps/memory/page.py`), Link in der Seitenleiste fuer angemeldete Benutzer.
Ist `VORNEQ_MEMORY_ENABLED` aus, liefert die Seite 404 und der Link fehlt.

* **Funktionen**: Einwilligung ein- und ausschalten, Notiz anlegen und bearbeiten, "Immer im Chat
  verwenden", Papierkorb, Wiederherstellen, endgueltig loeschen, alles loeschen, Export als JSON.
* **Keine Inhalte im HTML**: Der Browser laedt Notizen nur ueber die JSON-API. Er fuegt sie als
  Text ein, nie als HTML. Er speichert nichts lokal.
* **"Immer im Chat verwenden"** setzt die Wichtigkeit auf 8, sonst gilt 5. Eine andere Wichtigkeit,
  die ueber die API gesetzt wurde, bleibt beim Bearbeiten erhalten, solange der Haken gleich bleibt.
* **Laenge**: Neue Notizen auf der Seite sind auf 1000 Zeichen begrenzt, weil der Chat hoechstens
  so viel von einer Notiz verwendet. Die API erlaubt weiterhin 4096 Bytes.
* **Wiederherstellen**: neu ist `POST /api/memory/v1/memories/<id>/restore/`. Es braucht wie Loeschen
  und Export keine Einwilligung. Gibt es die Notiz inzwischen erneut, antwortet die API mit
  `duplicate_memory` und die Notiz bleibt im Papierkorb. Audit: `memory.record.changed`,
  Grund `USER_RESTORED`.
* **Hinweis zum Chat**: Die Seite sagt, ob Notizen im Chat verwendet werden
  (`VORNEQ_MEMORY_CONTEXT_ENABLED`).

## Migration

Erzeugt mit `makemigrations`; Abhaengigkeit auf den tatsaechlichen Bedarf
`ai_core.0003_conversation` (einziger Bezug: FK auf `AIConversation.id`) eingegrenzt.
Damit erzwingt Memory nicht `ai_core.0007-0009`. Keine Live-Migration.

## Bekannte Grenzen

* Halbes Leerzeichen (ZWNJ) wird entfernt; ein mit vollem Leerzeichen getrenntes Wort
  bleibt zwei Tokens.
* Kandidatenmenge der Suche: max. 500 neueste Treffer pro Anfrage, Ranking in Python.
* PostgreSQL-Nebenlaeufigkeitstests laufen nur auf PostgreSQL (auf SQLite: skipped).
