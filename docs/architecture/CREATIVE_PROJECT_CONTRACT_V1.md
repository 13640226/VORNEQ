# Gemeinsamer Projektvertrag für alle Studios V1 — Entwurf

Stand: 2026-12-30. Status: **DESIGN_ONLY**. Keine Migration, keine Verschiebung von Daten.

## 1. Vorhandenes wiederverwenden

| Bedarf | Vorhanden |
|---|---|
| Projekt und unveränderliche Versionen | `MusicProject`, `MusicScoreVersion` (`digest`, `parent_version_id`) |
| Exportierte Datei mit Prüfsumme, Herkunft, Lizenz | `MusicArtifact` |
| Herkunft und Eigentümer | `music_core/ownership.py`: `Provenance`, `OwnerRef` |
| Lizenz | `music_core/registry.py`: `LicenseRecord` |
| Ein- und Ausgaben, Rechtezweck, Preis je Einheit | `apps/ai_core/media_contracts` |

Die Musik ist damit das Muster. Eine zentrale Tabelle für alle Studios widerspräche PHIL-01 und PHIL-09. Jedes Studio behält eigene Daten. Gemeinsam ist nur ein kleiner, unveränderlicher Beleg für die Weitergabe.

## 2. Übergabebeleg `AssetReceipt`

```
schema          "vorneq.asset/1"
asset_id        UUID der exportierten Datei im Ursprungsstudio
studio          music | image | animation | video | game | document
kind            z. B. audio/midi, image/png, model/gltf-binary
sha256, size    der genauen Bytes
owner           OwnerRef
provenance      Art, Quelle, Vorgänger, Anteil der KI
license         LicenseRecord, mit Prüfstand
depends_on      Liste von asset_id + sha256
created_at      UTC
```

Regeln:

1. Ein Studio nimmt eine Datei nur mit passendem Beleg an und prüft Prüfsumme, Größe und Typ selbst.
2. Der Beleg ist kein Zugriffsrecht. Das Ursprungsstudio prüft bei jeder Übergabe den Eigentümer.
3. Eine Änderung erzeugt eine neue Version. Belege werden nie überschrieben.
4. Ist die Lizenz eines Bestandteils ungeklärt, ist auch das fertige Werk ungeklärt und nicht verkäuflich.
5. Kreise in `depends_on` und unbekannte Bestandteile werden abgelehnt.
6. Wird ein Bestandteil gelöscht, bleibt der Beleg ohne Dateiinhalt. Fertige Werke behalten die Kopie nur, wenn die Lizenz das erlaubt.

## 3. Weg eines Spiels

```
Bild -> Figur       Musik -> Titelmusik       Animation -> Bewegung
          \              |                  /
           ----------- Spiel (Version) ------------
                         |
        Vorschauvideo, Produktversion, Beitrag
```

Jeder Pfeil ist eine Handlung des Nutzers mit eigener Berechtigung. Veröffentlichen, Verkaufen und Bezahlen sind drei getrennte Schritte.

## 4. Erste Fassungen der Studios

| Studio | Kleinster nützlicher Umfang | Technik (Vorschlag) | Nicht in V1 |
|---|---|---|---|
| Spiele | Quiz und Rätsel aus Vorlagen; Spiel ist reine Datenbeschreibung | eigener Abspieler im Browser; Phaser und Godot prüfen, wenn Vorlagen nicht reichen | fremder Code, Mehrspieler |
| Video | Schnittliste: kürzen, reihen, Text, Untertitel, Musik | Schnittliste als Daten; FFmpeg nur in getrenntem Worker mit Grenzen | KI-Video, lange Filme |
| Animation | 2D-Ebenen, Schlüsselbilder für Lage, Drehung, Größe, Deckkraft | Daten plus Browser-Vorschau | 3D, Bewegungserfassung |

Gemeinsamer Vorteil: In V1 ist jedes Werk eine geprüfte Beschreibung und kein ausführbares Programm. `THIRD_PARTY_CODE_EXECUTION_GO = NO` bleibt eingehalten.

Zu Godot: Der Export ohne Threads ist die Voreinstellung und braucht keine besonderen Server-Kopfzeilen. Ein Godot-Spiel ist aber ausführbarer Code und braucht vor dem Einsatz eine eigene Herkunft (Domain) und Isolierung.

## 5. Reihenfolge

1. `AssetReceipt` als reiner Python-Vertrag mit Tests, zuerst für Musik.
2. Spielbeschreibung für Quiz mit Musik und Bild.
3. Zeitachse als gemeinsamer Vertrag für Animation und Video.

## 6. Entscheidungen des Eigentümers

- Beleg statt gemeinsamer Tabelle.
- Vorlagen vor fremdem Code.
- Reihenfolge Spiele, Animation, Video.

Quelle zu Godot, gelesen am 2026-12-30: https://docs.godotengine.org/en/latest/getting_started/workflow/export/exporting_for_web.html
