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
| Download | `GET …/download/<midi|musicxml|v2json>/` – `attachment`, `nosniff`, `no-store`, SHA-256 im Header. Nicht verlustfrei darstellbare V2-Daten → Hinweis und Rückleitung, nie stilles Kürzen. |
| Sprachen / RTL | Persisch (RTL), Deutsch, Englisch über das bestehende Shell-Layout; logische CSS-Eigenschaften. |

## Sicherheit

* Fremde Projekte/Versionen: immer 404 (kein 403, das die Existenz bestätigen würde), keine Änderung.
* Mutationen nur per POST mit CSRF-Token; GET auf Mutations-Routen → 405.
* Titel werden überall durch das Template-Escaping ausgegeben; Dateinamen sind auf `[a-z0-9-]` reduziert.
* Ressourcengrenzen je Nutzer: `VORNEQ_MUSIC_STUDIO_MAX_PROJECTS` (Standard 100) und
  `VORNEQ_MUSIC_STUDIO_MAX_VERSIONS` je Projekt (Standard 200); Überschreitung → 409.
* Die Composer-Grenzen (Takte, Tempo, Seed, Notenbudget) bleiben die des Kerns; das Formular spiegelt sie nur.

## Nachweise (lokal)

* `apps/music_studio/tests/test_music_studio_02a.py`: Flag aus/an, Registrierung, kompletter Lebenszyklus,
  Owner-Isolation, POST-/CSRF-Disziplin, XSS, Eingabegrenzen, Ressourcengrenzen, V2-Schutz beim Export,
  Laden ohne Partitur-Payload, fa/de/en + RTL, 100k-Noten-Version mit begrenzter Seitengröße.

## Nicht enthalten (nächste Stufen)

02B Piano Roll / Notenbearbeitung, 02C Web-Audio-Wiedergabe, 02D virtualisierte Darstellung großer Partituren.
Keine Hardware-Anbindung, keine Veröffentlichung, keine Live-Migration, kein Aktivieren des Flags.
