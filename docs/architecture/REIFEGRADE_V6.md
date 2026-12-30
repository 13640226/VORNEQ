# Reifegrade nach Programm V6.0

Stand: 2026-12-30, main `5af944c0`. Grundlage: Quelltext und Tests. Kein Zugriff auf Render, daher ist **kein** Bereich höher als M3 eingestuft, auch wenn er auf einer Umgebung läuft.

| Bereich | Heute | Beleg | Nächstes Ziel | Hindernis |
|---|---|---|---|---|
| KI-Chat | M3 | `apps/ai_core`, Testsuite | M4 | Drift auf Staging (#934), Ledger-Trennung |
| KI-Bilder | M3 | `apps/ai_core/image_generation` | M4 | Pillow-Frist 2027-01-31 |
| Dokumente, Notizen, Suche, Gedächtnis | M3 | eigene Apps mit Tests | M4 | Staging-Nachweis |
| Marketplace: Katalog, Prüfung, Download | M3 | `marketplace` | M3 mit Versionen | Käufer verlieren Zugriff bei Bearbeitung |
| Commerce und Provision | M0, Kandidat M2 | `feat/commerce-engine-offline-v1` | M2 | Tarif, Steuer, Recht |
| Musikstudio | M3 | `apps/music_studio` | M3 mit Rhythmus | Freigabe #952, Test am Genos |
| Rhythm Studio | M0, Kandidat M2 | #952 | M2 | Freigabe |
| Trading | M0, Kandidat M2 | #949 | M2 | Freigabe; Dashboard braucht Ausnahme |
| Profile | M3, nur privat | `apps/profiles` | M1 für öffentlich | Freeze, Migration |
| Social | M0 | dieser Zweig: Entwurf | M1 | Sicherheit von Inhalten |
| Sicherheit von Inhalten | M0 außer Marketplace-Prüfung | dieser Zweig: Entwurf | M1 | Person für Meldungen, Anwalt |
| Projektvertrag der Studios | M0; Muster in Musik | dieser Zweig: Entwurf | M1 | Entscheidung |
| Spiele, Video, Animation, 3D | M0 | – | M1 | Projektvertrag |
| Business Builder | M0 | – | M1 | Gateway V2 |
| Entwicklerplattform, Live, Nachrichten | M0 | – | – | bewusst später |

M0 = nicht vorhanden, M1 = Entwurf, M2 = Offline-Prototyp, M3 = getestete Umsetzung, M4 = Kandidat in Staging.
