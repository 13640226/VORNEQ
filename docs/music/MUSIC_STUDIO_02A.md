# MUSIC-STUDIO-02A — Studio-Shell und Projekt-Workspace

Stand: 2026-12-07. Baut auf MUSIC-STUDIO-01 (PR #822, Music Core V2 als kanonisches Modell) auf.
Kein neues kanonisches Modell, keine Migration, keine Änderung an Music Core.

## Umfang

| Bereich | Umsetzung |
|---|---|
| Navigation | `apps/music_studio/vorneq_app.py`: Registrierung im Platform-Shell **nur**, wenn `VORNEQ_MUSIC_STUDIO_ENABLED=True` beim Start. Ohne Flag: keine Route, kein Menüpunkt, keine Launcher-Kachel. |
| Flag pro Request | Jede View prüft das Flag zuerst (vor der Anmeldung): ausgeschaltet → 404, kein Login-Redirect. |
| Authentifizierung | `login_required` für alle Views. |
| Projektliste / Anlegen | `GET/POST /<lang>/music/` |
| Öffnen | `GET /<lang>/music/projects/<uuid>/` – Versionsverlauf ohne Laden der Partitur (`defer("score_json")`). |
| Speichern (Umbenennen) | `POST …/rename/` – ändert nur den Projekttitel; gespeicherte Versionen behalten ihren Export-Titel. |
| Neue Version | `POST …/compose/` – C01-Composer als Generator-Adapter, Speicherung als kanonische V2-Version (idempotent je Inhalt). |
| Löschen | `POST …/delete/` – nur mit exakter Titelbestätigung; löscht Projekt, Versionen und Artefakte. |
| Version / Artefakte | `GET /<lang>/music/versions/<uuid>/` – Übersicht je Spur (keine Darstellung pro Note), Export-Liste. |
| Export erzeugen | `POST …/export/<midi|musicxml|v2json>/` (CSRF) – erzeugt das Artefakt einmalig und leitet zum Download weiter. Nicht verlustfrei darstellbare V2-Daten → Hinweis und Rückleitung, nie stilles Kürzen. |
| Download | `GET/HEAD …/download/<kind>/` – **nur lesend**: liefert ein bereits erzeugtes, geprüftes Artefakt (`attachment`, `nosniff`, `no-store`, SHA-256-Header); fehlt es → 404, es wird nichts erzeugt. |
| Sprachen / RTL | Persisch (RTL), Deutsch, Englisch über das bestehende Shell-Layout; logische CSS-Eigenschaften. |

## Sicherheit

* Fremde Projekte/Versionen: immer 404 (kein 403, das die Existenz bestätigen würde), keine Änderung.
* Mutationen nur per POST mit CSRF-Token; GET auf Mutations-Routen → 405.
* Titel werden überall durch das Template-Escaping ausgegeben; Dateinamen sind auf `[a-z0-9-]` reduziert.
* Ressourcengrenzen (Settings, Standardwerte; Überschreitung → 409, laufender Auftrag → 429):

  | Setting | Standard | Bedeutung |
  |---|---|---|
  | `VORNEQ_MUSIC_STUDIO_MAX_PROJECTS` | 100 | Projekte je Nutzer |
  | `VORNEQ_MUSIC_STUDIO_MAX_VERSIONS` | 200 | Versionen je Projekt |
  | `VORNEQ_MUSIC_STUDIO_MAX_USER_BYTES` | 256 MiB | gespeicherte Partitur- + Artefakt-Bytes je Nutzer |
  | `VORNEQ_MUSIC_STUDIO_MAX_PROJECT_BYTES` | 128 MiB | dasselbe je Projekt |
  | `VORNEQ_MUSIC_STUDIO_MAX_ARTIFACT_BYTES` | 64 MiB | je Exportdatei |
  | `VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS` | 1 | gleichzeitige Compose-/Export-Aufträge je Nutzer (Cache-Slot, läuft nach 120 s ab) |

  Die Werte sind Produktgrenzen für den Hosted-Betrieb, keine Änderung der Music-Core-V2-Vertragsgrenzen
  (64 MiB Serialisierung, 100 000 Noten usw.). Endgültige Werte nach Messung der Render-Kapazität festlegen.
* Quota-Prüfung atomar: Zählen und Anlegen (Projekte, Versionen, Artefakte) laufen in einer Transaktion unter
  einer Zeilensperre des Nutzers (Reihenfolge: Nutzer, dann Projekt). Speicherverbrauch wird aus den Zeilen
  berechnet (Bytes, nicht Zeichen) – Löschen gibt Quota automatisch frei. Doppelte Artefakte verhindert die
  Unique-Constraint (Version, Format).
* Fehlerbehandlung: Integritätsfehler gespeicherter Daten (`IntegrityFailure`) sind ein Server-Vorfall –
  protokolliert (nur IDs), generische Seite mit Status 500, keine internen Details. Nicht darstellbare Exporte
  (`ExportUnrepresentable`) und Quota-Fälle sind kontrollierte Nutzerhinweise.
* Die Composer-Grenzen (Takte, Tempo, Seed, Notenbudget) bleiben die des Kerns; das Formular spiegelt sie nur.

## Nachweise (lokal)

* `apps/music_studio/tests/test_music_studio_02a_fixes.py`: parallele Projektanlage und parallele Versionen
  gegen Quota (PostgreSQL, Negativkontrolle ohne Sperre schlägt fehl), GET erzeugt nie Artefakte, HEAD,
  POST-Export idempotent, Byte-Quota je Nutzer/Projekt/Artefakt inkl. Freigabe nach Löschen, Job-Slot (429),
  generische Integritätsfehlerseite mit Logging, Manipulationserkennung.
* `apps/music_studio/tests/test_music_studio_02a.py`: Flag aus/an, Registrierung, kompletter Lebenszyklus,
  Owner-Isolation, POST-/CSRF-Disziplin, XSS, Eingabegrenzen, Ressourcengrenzen, V2-Schutz beim Export,
  Laden ohne Partitur-Payload, fa/de/en + RTL, 100k-Noten-Version mit begrenzter Seitengröße.

## Nicht enthalten (nächste Stufen)

02B Piano Roll / Notenbearbeitung, 02C Web-Audio-Wiedergabe, 02D virtualisierte Darstellung großer Partituren.
Keine Hardware-Anbindung, keine Veröffentlichung, keine Live-Migration, kein Aktivieren des Flags.
