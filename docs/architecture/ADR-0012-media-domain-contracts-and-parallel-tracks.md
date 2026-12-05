# ADR-0012 - Media Domain, Vertragshaertung und parallele Entwicklungsspuren (MM-01-FIX)

Status: vorgeschlagen. Nur Offline-Vertraege und Architektur; keine Migration, keine Route,
kein Provider-Aufruf. Eigentuemerfreigabe OWNER-AUTH-MM01FIX-20261205-01.
LIVE_RELEASE_HOLD = PRESERVED.

Basis: `bbc29c4dfbdcbdebc4cc943c339f8eb10260bdbf` (PR #812, MM-01). `multimodal_lab.py`
bleibt byte-identisch (Test `V1CompatibilityTests`); der versiegelte MM-01-Nachweis bleibt gueltig.

## 1. Entscheidung

Ein gemeinsames Paket `apps/ai_core/media_contracts/` (nur Standardbibliothek) liefert:

| Modul | Inhalt | Behebt |
| --- | --- | --- |
| `pricing.py` | `PricingUnit`, mehrteilige Ganzzahl-Kosten mit `billing_increment`, Obergrenze 2**63-1, `settle` ohne stilles Kappen | - |
| `tariff.py` | unveraenderliche `TariffVersion`, Digest-Pin, nur `APPROVED`, halboffenes Fenster, synthetische Quelle nie fuer externen Versand | - |
| `capability.py` | `CapabilityContract` V2: Schluessel = Operation, `InputSlot` mit Rolle und Kardinalitaet, `InstructionPolicy`, `allowed_models`, `ExecutionClass` | F2, F3, F4, F5 |
| `catalog.py` | 17 Vertraege (deckungsgleich mit MM-01), 12 synthetische Modelle, eigener Offline-Provider `mock-multimodal-v2` | F5 |
| `identity.py` | kanonisches JSON (NFC, UTC, keine Gleitkommazahl), Domain-Trennung, Idempotency-Key (Akteur, UUID) getrennt vom Inhalts-Fingerprint | - |
| `rights.py` | `RightsGrant`, `VoiceConsent`, `CatalogVoice` an Asset-Version, Zweck, Fenster und Widerruf gebunden | F7 |
| `text_policy.py` | Unicode-Politik: ZWNJ/ZWJ/LRM/RLM/ALM erlaubt; Bidi-Override/Isolate, Steuer-, Privat- und nicht zugewiesene Zeichen abgelehnt | F8 |
| `fin12_states.py` | reine FIN12-Zustandsmaschine; Reservierung vor Versandabsicht; `UNCERTAIN` ohne Freigabe, Neuversand oder Abbruch | - |
| `evaluate.py` | `evaluate_v2`: identische Gates wie MM-01, liefert nur ein synthetisches Angebot | - |

F9 (privates `_resolve`) bleibt bewusst unveraendert: `provider_resolution.py` wird in dieser
Stufe nicht angefasst; `_resolve` ist dort als interne, vertrauenswuerdige Engine dokumentiert.

`EXTERNAL` und `LOCAL_PROCESSING` werden in MM-01-FIX bedingungslos abgelehnt
(`ExternalDispatchDenied`), bevor ein Resolver aufgerufen wird.

## 2. Bewusst beibehaltene Einschraenkung

Ein Eingabe-Asset muss weiterhin zum Konversationsbereich der Anfrage gehoeren (wie MM-01).
`project_id` fliesst nur in den Fingerprint ein und gewaehrt keinen Zugriff. Projektweite
Nutzung erst nach echter Projekt-Autorisierung (Unified Projects).

## 3. Media Domain (Entwurf, Migration erst in MM-02A)

**Namenskonflikt:** `apps/media` existiert bereits (`MediaAsset`, `MediaEmbedding`) als
oeffentliche Discovery-/Aehnlichkeitsdomaene ohne Eigentuemer, mit `FileField`. Die private
Nutzer-Mediendomaene wird **nicht** dort angelegt und nutzt **keine** gleichnamigen Modelle,
damit kein privates Objekt versehentlich ueber oeffentliche Pfade erreichbar wird.
Vorschlag: eigene App `apps/private_media` (Modellpraefix `Private`).

| Entitaet | Kernfelder | Invariante |
| --- | --- | --- |
| PrivateAsset | owner (FK auf `AUTH_USER_MODEL`, vorhandener PK-Typ), conversation (heute Pflicht), project (spaeter), current_version | current_version gehoert zum selben Asset |
| PrivateAssetVersion | asset, version, content_digest, generierter storage_key, state (QUARANTINED/VALIDATED/REJECTED/DELETED), provenance | unveraenderlich; storage_key nie aus Nutzereingabe |
| PrivateDerivative | Quelle, Art (SANITIZED, THUMB, FRAME, STEM, TRANSCODE), Parameter-Digest | Modelle sehen nur SANITIZED |
| MediaJob | actor, operation, contract_version, idempotency_key, content_fingerprint, tariff_digest, fin12_state | eindeutig (actor, request_uuid) |
| MediaJobInput | job, position, role, asset_version | eindeutig (job, position); null Eingaben zulaessig |
| MediaJobOutput | job, position, asset_version | Veroeffentlichung erst nach Validierung und Abrechnung |
| RightsGrant / VoiceConsent | wie `rights.py` | Widerruf stoppt neue Jobs |

Kein Abgleich von Inhalts-Digests ueber Mandantengrenzen (Informationsleck). Mandantenfeld erst,
wenn das reale Organisationsmodell im Code feststeht. Voraussetzungen: PR #630 (Migrations-
Autorisierung), PR #662 (Signed-URL-TTL) und PR #661 (Image-Preflight).

## 4. Decoder-Isolation und Provider-Adapter

Zwei getrennte Rollen, nie im selben Prozess:

* **Decoder**: keine Secrets, keine Provider-Zugangsdaten, kein Netzwerk wo technisch moeglich,
  non-root, begrenzt in CPU/RAM/PID/Zeit/Temp-Speicher. FFmpeg/ffprobe sind Parser fuer
  nicht vertrauenswuerdige Daten: `-protocol_whitelist file`, feste Demuxer-/Codec-Liste,
  Grenzen fuer Pixel, Dauer, Frames, Kanaele, Abtastrate vor vollstaendigem Dekodieren.
  Keine URL-Eingaben. Ausgaben werden ebenfalls validiert.
* **Provider-Adapter**: nur freigegebene Endpunkte, explizites Provider/Modell, FIN12-Admission
  und verifizierter Tarif vor dem Versand, kein Fallback, keine automatische Wiederholung nach
  unsicherem Versand, keine direkte Veroeffentlichung.

**Ungeprueft:** ob Render pro Prozess Netzwerk sperren oder Container isolieren kann. Falls nicht:
eigener Worker ohne Secrets, Ein-/Ausgabe nur ueber privaten Speicher. Keine Sandbox gilt als
ausbruchsicher.

## 5. FIN12 vor jedem bezahlten Versand

Reihenfolge (`fin12_states.py`): validated -> rights_ok -> resolved -> tariff_pinned -> quoted ->
reserved -> queued -> claimed -> dispatch_intent -> dispatched -> result_received ->
result_valid -> settled -> published_private.

* Fehler oder Abbruch vor `dispatch_intent`: `failed_before_dispatch` / `cancelled_before_dispatch`;
  Freigabe nur bei tatsaechlich gehaltener Reservierung.
* Verbindungsverlust nach `dispatch_intent`: `uncertain`. Nur signierter Terminal-Beleg,
  signierter Nicht-Ausfuehrungsnachweis oder Recovery-Grant fuehren weiter.
* Beobachtete Kosten ueber der Reservierung: `reconciliation_required`, nie stilles Kappen.
* Ungueltiges Ergebnis: `quarantined_result` -> `settled_withheld`, nie veroeffentlicht.

Integration in den bestehenden Ledger (`reserve_with_config`, Image-Pfad) in eigener Stufe;
kein paralleles Abrechnungssystem. Keine Behauptung verteilter Atomaritaet.

## 6. Unabhaengiger Composer (symbolisch, lokal)

Ziel: echte, editierbare Musik ohne bezahlten Provider und ohne Decoder-Risiko.

1. C1 Datenmodell: Score -> Track -> Note(pitch 0..127, velocity 1..127, start_tick, dur_tick > 0,
   channel 0..15), Tempo-Map, Taktart, Tonart; Obergrenzen fuer Spuren (16) und Ereignisse.
   Kein SysEx in Ein- oder Ausgabe; Meta-Events nur aus Positivliste.
2. C2 regelbasierter Generator mit festem `seed` (deterministisch, testbar): Skala,
   Akkordfolgen je Stil, Melodie, Bass, Drums, Arpeggio.
3. C3 Export: Standard MIDI File und MusicXML (Bibliotheken nach Lizenzpruefung).
4. C4 Oberflaeche: Piano Roll, Wiedergabe im Browser mit lizenzgepruefter SoundFont.

Persische Vierteltoene (koron/sori) sind in Standard-MIDI nur per Pitch Bend je Kanal
darstellbar; das wird im Datenmodell von Anfang an vorgesehen. Ein symbolischer Composer ist
kein vollstaendiger Audio-Songgenerator und wird nicht so beworben.

## 7. Parallele Spuren

| Spur | Stufen | Kosten durch Provider | Voraussetzung |
| --- | --- | --- | --- |
| Local Music Studio | MM-07A Composer C1-C3 (ohne UI) -> C4 UI (eigene Route-Freigabe) -> MM-07B DSP-Analyse -> MM-09 Mix/Master DSP | keine | MM-01-FIX; fuer MM-07B/MM-09 zusaetzlich Secure Media |
| Secure Media | MM-02A private Media Domain -> MM-02B Speicher + Quarantaene -> MM-02C Kamera/Foto -> MM-04 Video-Intake + Decoder | keine (Speicher/CPU) | PR #630, #662, #661 |
| Bezahlte KI | FIN12 operativ + Worker-Verifikation -> Provider-Auswahl mit verifiziertem Tarif/Lizenz/DPA -> MM-03 Vision/OCR -> MM-05/06/08/10/11 | ja | separate Eigentuemerfreigaben |

Die beiden ersten Spuren sind unabhaengig voneinander und von bezahlten Providern lieferbar.
Stem-Trennung per ML (z. B. Demucs) und lokale Audio-Generierung brauchen GPU-Infrastruktur
und bleiben bis dahin zurueckgestellt.

## 8. Ungepruefte Annahmen

* Render: Netzwerksperre pro Prozess, Container-Isolation, GPU-Verfuegbarkeit.
* Lizenzen: Essentia (AGPL-3.0 laut Projektangaben), FFmpeg-Build (LGPL/GPL je Codec),
  Modellgewichte (z. B. Demucs) getrennt vom Code; librosa, music21, mido vor Einsatz pruefen.
* Preis-Einheiten `CHARACTER` und `REQUEST` erst nach Abgleich mit offizieller Provider-Doku.
* Unicode-Tabellen haengen von der Python-Version ab (3.11/3.12/3.14 in CI).

## 9. Nicht-Ziele

Keine Migration, keine HTTP-Route, keine UI, keine echte Medienverarbeitung, kein
Provider-Versand, kein Ledger-Schreibzugriff, keine dauerhafte Replay-Abwehr, keine echte
Stimmklonung, keine Aenderung am Produktionskatalog, an Workflows oder am Ruleset.
