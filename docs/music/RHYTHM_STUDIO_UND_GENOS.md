# Rhythm Studio und Yamaha Genos — Stand und Grenzen

Stand: 2026-12-30. Reiner Offline-Kern in `apps/ai_core/music_composer/rhythm_studio.py`.
Keine Route, kein Formular, keine Migration, keine Verbindung zu einem Gerät.

## Was der Kern kann

- Ein Rhythmus besteht aus Mustern je Abschnitt: Intro, Main A–D, Fill A–D, Break, Ending.
- Muster sind Textraster: Schlagzeug `o x X`, Akkorde `o x X -`, Bass `R 3 5 8 -`. Einzelne Schritte lassen sich ändern; das alte Muster bleibt erhalten.
- Auflösung je Schlag: Achtel, Triolen oder Sechzehntel. Taktarten: 3/4 und 4/4.
- `arrange` setzt Akkorde (Stufen) und Tempo je Abschnitt um und liefert das vorhandene `Score`-Modell. MIDI, MusicXML und V2 laufen dadurch über die vorhandenen, geprüften Schreiber.
- Drei eigene Beispielrhythmen: Pop, Shuffle, Walzer.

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

- Kein 6/8 und keine zusammengesetzten Takte: Das C01-Modell erlaubt nur Viertel als Zähleinheit. Für persische Rhythmen ist das der wichtigste nächste Schritt; er ändert das gemeinsame Modell und seine festgeschriebenen MIDI-Prüfsummen und braucht deshalb einen eigenen PR.
- Nur leitereigene Akkorde in Dur und natürlichem Moll, keine Vierteltöne im MIDI-Export.
- Kein Audio: Es entstehen Noten, kein Klang.

## Abnahme vor einer Oberfläche

1. Exportierte Datei auf einem Genos geladen und abgespielt; Gerät, Firmware und Prüfsumme notiert.
2. Kanal 10, Tempo und Abschnittslängen am Gerät geprüft.
3. Architekturausnahme für Formular und Route erteilt.

Quelle: Yamaha, Genos Specs, https://usa.yamaha.com/products/musical_instruments/keyboards/arranger_workstations/genos/specs.html (gelesen 2026-12-30).
