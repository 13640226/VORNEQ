# Social MVP V1 — Architekturentwurf

Stand: 2026-12-30, geprüft gegen main `5af944c0`; `apps/profiles`, `apps/content` und `apps/media` sind seitdem unverändert. Status: **DESIGN_ONLY**. `PUBLIC_SOCIAL_LAUNCH_GO = NO`.
Neue App, Routen und Tabellen brauchen eine Ausnahme vom Architecture Freeze und eine Freigabe der Migration.

## 1. Bestand

| Baustein | Vorhanden | Verwendbar für |
|---|---|---|
| `apps/profiles` | Bild, Text, Bearbeiten; nur für den Nutzer selbst sichtbar | privater Teil des Profils |
| `apps/content` | redaktionelle Artikel, Kategorien, Schlagwörter; kein Nutzer als Autor | nicht für Beiträge von Nutzern |
| `apps/media` | Medien ohne Eigentümer, für redaktionelle Suche | nicht für private Uploads |
| `marketplace` | Prüfen und Freigeben mit Protokoll | Vorbild für Moderation |
| `apps/audit` | unveränderliche Ereignisse | Nachweis von Entscheidungen |
| `apps/core/account_deletion.py` | Kontolöschung mit 14 Tagen Frist | muss Beiträge einschließen |
| Folgen, Beiträge, Kommentare, Reaktionen, Feed, Melden, Blockieren | **fehlt vollständig** | |

`apps/content` und `apps/media` dürfen nicht für Beiträge umgewidmet werden: Ihnen fehlen Eigentümer und Sichtbarkeit, und ihr Zweck ist redaktionell.

## 2. Vorschlag: eine neue App `apps/social`

| Tabelle | Wichtigste Felder | Regeln |
|---|---|---|
| `PublicProfile` | Nutzer, Handle, Anzeigename, Text, sichtbar ja/nein | freiwillig; standardmäßig aus; nie E-Mail oder Benutzername |
| `Post` | Autor, Text, Sichtbarkeit, Zustand, Verweis | höchstens ein Bild und ein Verweis auf ein eigenes Projekt oder Produkt |
| `Comment` | Beitrag, Autor, Text, Zustand | eine Ebene |
| `Follow` | Folgender, Gefolgter | eindeutig; nicht sich selbst |
| `Reaction` | Beitrag, Nutzer, Art | eine je Nutzer |
| `Bookmark` | Beitrag, Nutzer | nur für den Nutzer sichtbar |
| `Block` | Blockierender, Blockierter | wirkt in beide Richtungen |
| `Report` | Gegenstand, Grund, Meldender, Zustand | Meldender bleibt für den Gemeldeten verborgen |

## 3. Eine Stelle entscheidet über Sichtbarkeit

Feed, Profil, Suche, Direktlink, Benachrichtigung und Vorschau verwenden dieselbe Funktion `visible_posts(viewer)`. Sichtbar ist ein Beitrag nur, wenn alles zutrifft:

1. Zustand ist veröffentlicht.
2. Das Konto des Autors ist aktiv, und das Profil ist öffentlich.
3. Zwischen Betrachter und Autor besteht keine Blockierung, in keiner Richtung.
4. Die Zielgruppe (alle, Folgende, nur ich) schließt den Betrachter ein.

Ein nicht sichtbarer Beitrag antwortet genau wie ein nicht vorhandener.

## 4. Feed

- V1 zeigt gefolgte Personen in zeitlicher Reihenfolge und eine Entdecken-Seite mit neuen Beiträgen je Thema.
- Kein Lernen aus Verhalten, keine Verweildauer, kein endloses Nachladen.
- Seitenweise mit Cursor (Zeit und Kennung), damit nichts doppelt oder verloren erscheint.
- Werbung ist nicht Teil von V1.

## 5. Reihenfolge

| Schritt | Inhalt | Bedingung |
|---|---|---|
| S1 | Melden, Blockieren, Prüfung, Widerspruch, Kontolöschung | `CONTENT_SAFETY_V1.md` abgenommen |
| S2 | öffentliches Profil, Beitrag mit Text, Folgen, zeitlicher Feed | S1 getestet |
| S3 | Bilder, Kommentare, Reaktionen, Merken | Bildprüfung ohne Pillow-Ausnahme |
| S4 | Verweis auf Produkt und Projekt | Marketplace-Versionen |
| später | Gruppen, Nachrichten, Videos, Live | je eigene Prüfung |

## 6. Abnahme von S1 und S2

1. Jede Sichtbarkeitsregel hat einen Test je Fläche (Feed, Profil, Direktlink, Suche).
2. Blockieren wirkt sofort und in beide Richtungen, auch auf alte Beiträge.
3. Löschen des Kontos entfernt Beiträge, Reaktionen und Folgen nach der Frist; eine laufende Meldung bleibt ohne Namen erhalten.
4. Fremde Beiträge lassen sich über geratene Kennungen weder lesen noch ändern noch melden, wenn sie unsichtbar sind.
5. Text wird immer maskiert ausgegeben; Verweise tragen `rel="ugc nofollow noopener"`.
6. Obergrenzen für Beiträge, Folgen und Meldungen je Stunde.
7. Deutsch, Englisch und Persisch, Tastatur, Screenreader und 200 % Schriftgröße geprüft.
8. Export enthält die eigenen Beiträge.

## 7. Entscheidungen des Eigentümers

- Freeze-Ausnahme für `apps/social` mit genau diesem Umfang.
- Mindestalter für ein öffentliches Profil.
- Wer prüft Meldungen, und in welcher Frist?
