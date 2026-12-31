# Reifegrade nach Programm V6.0

Stand: 2026-12-31, nach dem Merge von #949. Grundlage: Quelltext und Tests. Kein Zugriff auf Render, daher ist **kein** Bereich höher als M3 eingestuft, auch wenn er auf einer Umgebung läuft.

| Bereich | Heute | Beleg | Nächstes Ziel | Hindernis |
|---|---|---|---|---|
| KI-Chat | M3 | `apps/ai_core`, Testsuite | M4 | Drift auf Staging (#934), Ledger-Trennung |
| KI-Bilder | M3 | `apps/ai_core/image_generation` | M4 | Pillow-Frist 2027-01-31 |
| Dokumente, Notizen, Suche, Gedächtnis | M3 | eigene Apps mit Tests | M4 | Staging-Nachweis |
| Marketplace: Katalog, Prüfung, Download | M3 | `marketplace` | M3 mit Versionen | Käufer verlieren Zugriff bei Bearbeitung; Dateitausch seit #959 gesperrt |
| Commerce und Provision | M2 | `marketplace/commerce` (#955) | M3 | Tarif, Steuer, Recht, Migration |
| Musikstudio | M3 | `apps/music_studio` | M3 mit Rhythmus | Oberfläche für den Rhythmus, Test am Genos |
| Rhythm Studio | M2 | `music_composer/rhythm_studio.py` (#952) | M3 | Freeze-Ausnahme für die Oberfläche |
| Trading | M2 | `apps/trading_studio` (#949) | M3 | Dashboard braucht Freeze-Ausnahme |
| Profile | M3, nur privat | `apps/profiles` | M1 für öffentlich | Freeze, Migration |
| Social | M1 | `docs/social/SOCIAL_MVP_V1.md` | M2 | Sicherheit von Inhalten |
| Sicherheit von Inhalten | M1, dazu Marketplace-Prüfung | `docs/social/CONTENT_SAFETY_V1.md` | M2 | Person für Meldungen, Anwalt |
| Projektvertrag der Studios | M1; Muster in Musik | `CREATIVE_PROJECT_CONTRACT_V1.md` | M2 | Entscheidung |
| Spiele, Video, Animation, 3D | M0 | – | M1 | Projektvertrag |
| Business Builder | M0 | – | M1 | Gateway V2 |
| Entwicklerplattform, Live, Nachrichten | M0 | – | – | bewusst später |

M0 = nicht vorhanden, M1 = Entwurf, M2 = Offline-Prototyp, M3 = getestete Umsetzung, M4 = Kandidat in Staging.
