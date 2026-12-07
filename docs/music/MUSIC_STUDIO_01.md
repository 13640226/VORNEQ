# MUSIC-STUDIO-01 — Produktfundament

Status: implementiert, Feature-Flag `VORNEQ_MUSIC_STUDIO_ENABLED` standardmäßig **aus**. Es gibt noch keine URL und keine UI.

## Bestand (vorher auf `main`) und neu
| Baustein | Status |
|---|---|
| Pitch, Notes, Scales, Chords, Harmony, Melody, Rhythm, Arrangement, Score | vorhanden (`music_core`, `music_composer`) |
| MIDI-Export | vorhanden (`export_midi`) |
| **MusicXML-Export (4.0, score-partwise)** | neu: `music_composer/musicxml.py` |
| **MusicXML-Validierung** | neu: Rundlauf. Jede Note (Tonhöhe, Velocity, Start, Dauer) wird aus dem XML zurückgewonnen und muss exakt der Partitur entsprechen. DOCTYPE und Entities werden abgewiesen. |
| **Projektmodell** | neu: `MusicProject` (gehört einem Nutzer, wird beim Löschen des Nutzers mitgelöscht) |
| **Score- und Versionsspeicherung** | neu: `MusicScoreVersion`, unveränderlich, kanonisches JSON, SHA-256-Digest, fortlaufende Nummer, idempotent nach Inhalt |
| **Artifact Registry (erste Fassung)** | neu: `MusicArtifact`, exakte Bytes plus SHA-256, einmal pro Version und Format gespeichert, Integrität bei jedem Lesen geprüft |
| **LicenseRecord und Provenance** | aus `music_core` wiederverwendet: `Provenance("C01_COMPOSER", OwnerRef(user), source_ref=sha256:<digest>)` und `LicenseRecord(USER_OWNED)`, beide als kanonische Bytes am Artefakt |
| **Export-Vertrag** | `music-export-v1`: `ExportResult` mit Dateiname, Content-Type, SHA-256, Größe, Inhalt, Herkunft und Lizenz |
| **MIDI-Kompatibilität** | MusicXML und MIDI nehmen exakt dieselben Eingaben an (`validate_score(for_midi=True)`, keine Mikrotöne). Beide werden in denselben Tests geprüft. |

## Abbildung nach MusicXML
- `divisions = 480`, also gleich der PPQ der Partitur.
- Taktübergreifende Noten werden getrennt und mit Tie verbunden.
- Überlappende Noten werden zu Stimmen (`<backup>`), gleichzeitig beginnende Noten gleicher Dauer zu `<chord/>`.
- Die Velocity steht im Attribut `dynamics`.
- Schlagzeug wird als `<unpitched>` mit einem Instrument pro MIDI-Taste geschrieben; die exakte Taste bleibt erhalten.
- Tempowechsel als `<sound tempo>`, Abschnitte als Probenzeichen.

## Nachweise
- Rundlauf für alle Stile × 24 Tonarten × 3/4- und 4/4-Takt (240 Partituren).
- Unabhängige Gegenprüfung mit dem Drittparser **music21**: Notenzahl, Taktart und Tonart stimmen überein. Der Test läuft nur, wenn music21 installiert ist; es ist **keine** neue Laufzeit-Abhängigkeit.
- Erkennung von Manipulationen am XML und an gespeicherten Artefakten, Trennung zwischen Nutzern, Schalter standardmäßig aus.

## Bewusst noch nicht enthalten (MUSIC-STUDIO-02 ff.)
Player, Piano Roll, Vorschau, Bearbeitung, URLs und UI, KI-Erzeugung, Veröffentlichung. Gemeinsame Bausteine für eine Creation Core werden erst herausgelöst, wenn ein zweites Studio sie braucht.

## Live-Wirkung
Neue Migration `music_studio.0001_initial` (nur neue Tabellen). Bei ausgeschaltetem Schalter ist sie wirkungslos. Die Anwendung auf Staging oder Production braucht eine Owner-Freigabe.
