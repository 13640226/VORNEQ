# Rhythm Studio und Yamaha Genos — Stand und Grenzen

Stand: 2026-12-30. Reiner Offline-Kern in `apps/ai_core/music_composer/rhythm_studio.py`.
Keine Route, kein Formular, keine Migration, keine Verbindung zu einem Gerät.

## Was der Kern kann

- Ein Rhythmus besteht aus Mustern je Abschnitt: Intro, Main A–D, Fill A–D, Break, Ending.
- Muster sind Textraster: Schlagzeug `o x X`, Akkorde `o x X -`, Bass `R 3 5 8 -`. Einzelne Schritte lassen sich ändern; das alte Muster bleibt erhalten.
- Auflösung je Schlag: Achtel, Triolen oder Sechzehntel. Taktarten: 3/4, 4/4 und 6/8.
- `arrange` setzt Akkorde (Stufen) und Tempo je Abschnitt um und liefert das vorhandene `Score`-Modell. MIDI, MusicXML und V2 laufen dadurch über die vorhandenen, geprüften Schreiber.
- Vier eigene Beispielrhythmen: Pop, Shuffle, Walzer, 6/8.

## Yamaha Genos

| Punkt | Stand | Grundlage |
|---|---|---|
| Standard-MIDI-Datei Format 0 und 1 abspielen | laut Hersteller unterstützt; VORNEQ schreibt Format 1 | Yamaha, Genos Specs |
| Klänge nach GM, GM2, XG, GS bei Songs | laut Hersteller unterstützt; VORNEQ sendet nur Program Change | Yamaha, Genos Specs |
| Schlagzeug auf Kanal 10, Noten 35–81 | GM-Bereich, im Code erzwungen | General MIDI |
| Bank Select für einzelne Genos-Stimmen | nicht umgesetzt; Data List war nicht abrufbar | offen |
| Kanalbelegung von Styles, Registrierungen | nicht geprüft | offen |
| Style-Dateien SFF und SFF GE | nicht unterstützt; Herstellerformat ohne vorliegende öffentliche Beschreibung | offen |
| WAV-Wiedergabe | laut Hersteller 44,1 kHz, 16 Bit, Stereo. Die VORNEQ-Audiobibliothek nimmt auch 48 kHz, 24 Bit und Mono an; solche Dateien brauchen vorher eine Umwandlung | Yamaha, Genos Specs; `audio_library` |
| Wiedergabe auf einem echten Genos | nicht getestet | braucht Freigabe und Gerät |

KORG-Styles sind ein eigenes Format und mit Yamaha nicht austauschbar. Für KORG liegt noch keine geprüfte Quelle vor.

## Grenzen

- Keine weiteren zusammengesetzten oder ungeraden Takte (etwa 12/8, 5/8, 7/8) und kein Taktwechsel innerhalb eines Stücks.
- Die LAB-Annahme fremder MIDI-Dateien (`intake_midi.py`) kennt weiter nur 3/4 und 4/4.
- Nur leitereigene Akkorde in Dur und natürlichem Moll, keine Vierteltöne im MIDI-Export.
- Kein Audio: Es entstehen Noten, kein Klang.

## 6/8

- Ein Takt hat 1440 Ticks: zwei punktierte Viertel zu 720, sechs Achtel zu 240. 3/4 hat dieselbe Länge, aber drei Schläge; beide Exporte unterscheiden die Taktart, und die Prüfer lehnen eine Verwechslung ab.
- Das Tempo wird in punktierten Vierteln je Minute angegeben. Der Kern rechnet es in Viertel um (120 wird 180). Ungerade Werte werden abgelehnt, weil der Kern nur ganze Viertelwerte speichert; es wird nichts still gerundet.
- MIDI: Taktart `6, 3, 36, 8` (36 MIDI-Takte je punktierter Viertel). MusicXML: `6/8` mit punktierter Viertel als Metronomangabe und Vierteltempo für die Wiedergabe.
- Die Taktlänge steht jetzt an einer Stelle (`TimeSignature.bar_ticks`). Alle festgeschriebenen MIDI-Prüfsummen für 3/4 und 4/4 sind unverändert.
- Der Beispielrhythmus ersetzt Tombak und Daf durch Conga und Tamburin aus General MIDI. Er ist eine technische Skizze. Ob er musikalisch als persischer 6/8 trägt, muss ein Musiker beurteilen.

## Warum der Kern in `ai_core/music_composer` liegt

`music_studio` ist die Anwendungsschicht: Projekte, Rechte, Speicherung, Export, Oberfläche. Es importiert den Musikkern aus `ai_core`; umgekehrt importiert der Kern nichts aus `music_studio` und kein Django. Rhythm Studio braucht nur `Score`, Harmonie und Tonleitern aus dem Kern und liefert wieder einen `Score`. Es ergänzt keine App, keine Route und keine Tabelle. In `music_studio` gibt es keine Musterbearbeitung; nichts ist doppelt. Eine Verschiebung würde die Abhängigkeit umkehren.

## Abnahme vor einer Oberfläche

1. Exportierte Datei auf einem Genos geladen und abgespielt; Gerät, Firmware und Prüfsumme notiert.
2. Kanal 10, Tempo und Abschnittslängen am Gerät geprüft.
3. Architekturausnahme für Formular und Route erteilt.

Quelle: Yamaha, Genos Specs, https://usa.yamaha.com/products/musical_instruments/keyboards/arranger_workstations/genos/specs.html (gelesen 2026-12-30).
