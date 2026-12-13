# VORNEQ Global Experience V10 — VIS-01 + VIS-02

Stand: 2026-11-28 · Basis: `main` @ `1e498629f113198502a20f4225452b591a7ef91b`

Positionierung: **Intelligence. Knowledge. Creation.** — „Ein Arbeitsbereich für das, was zählt.“

## Umfang

- **VIS-01 Signature Design System (Index-Scope):** neue, klar benannte Komponenten-Tokens `--vq10-*` in
  `assets/css/index-workspace-v10.css`, ausschließlich unter `.vq-ix10` definiert und aus den bestehenden
  semantischen Tokens (`--color-*`, `--vq-*`) abgeleitet. Kein globales `:root`, keine Überschreibung von
  `--space-*`, `--color-*`, `--font-*` oder `--radius-*`, keine Theme-Selektoren. Alle Paletten
  (navy, vorneq, light, dark, blue, gold, emerald, purple, system) bleiben unverändert wirksam.
- **VIS-02 Index Workspace V10:** neue Partials unter `templates/home/v10/`, `templates/index.html` nutzt sie.
  App Shell, Sidebar, Drawer, Bottom-Navigation und Command Palette bleiben unverändert.

## Informationsarchitektur (vorher → nachher)

| V8 (belegt durch Baseline-Screenshots) | V10 |
|---|---|
| Hero, Composer, Chips, zwei Vergleichskacheln, Quick Actions, danach 11 gleichförmige App-Karten | Kompakter Hero mit Composer; KI-Zugang und Suchvorschläge direkt unter dem Composer |
| „Recent work“ erst nach allen App-Karten (Desktop ~1450 px, Mobil am Seitenende) | „Weiterarbeiten“ direkt nach den Quick Actions, daneben „Nachweise und Quellen“ |
| Launcher ohne Gruppierung | Launcher in vier Gruppen: Intelligenz, Wissen, Kreativität, Arbeitsbereich und Marktplatz |

## Unveränderte Verträge

- Suche: ein Formular `role="search"`, `GET` an `search_page`, Feld `q`, `maxlength="200"`, `required`.
- JavaScript-Hooks unverändert: `data-vq-ai-workspace`, `data-vq-composer`, `data-vq-composer-input`,
  `data-vq-composer-count`, `data-vq-example`, `data-vq-prompt`, `#vq-ix-question`,
  `aria-describedby="vq-ix-search-limitation"`; `assets/js/homepage-ai-workspace-v1.js` unverändert.
- KI-Gates unverändert: `phase_c_chat_enabled`, `chat_history_available`/`chat_history_label`,
  `image_studio_enabled`, `request.user.is_authenticated`. Drei Zustände: aktiv (Link `data-vq-phase-c-link`),
  nur Verlauf (Link `data-vq-history-link`), nicht verfügbar (nicht interaktiver Hinweis).
- Zuletzt bearbeitet: nur `recent_documents`/`recent_notes` aus `config.views._recent_work_for`
  (eigentümerbezogene Domain-Services). Gäste: statischer Anmeldehinweis, keine Datenbankabfrage.
- Nicht verfügbare Anwendungen bleiben nicht interaktive `<div>`-Elemente, nie Links.
- Hinweis „Eine Quellenangabe ist keine Garantie für Wahrheit.“ bleibt erhalten.
- Das Icon-Sprite `templates/home/v8/_icons.html` wird weiterverwendet (auch von Suche, Chat, Bildstudio,
  Wissen). V8-Partials und `index-workspace-v8.css` bleiben im Repository, werden vom Index aber nicht mehr geladen.

## Typografie

Keine Web-Fonts, keine externen Ressourcen. Es werden die vorhandenen System-Font-Stacks
(`--font-family-ui`, `--font-family-fa`) genutzt. Persisch: Zeilenhöhe 1,8 bzw. 1,45 für die Überschrift,
kein Letter-Spacing, keine Großschreibung der Gruppentitel.

## Neue Übersetzungen (FA/DE)

„Search, discover, create and continue your work in one workspace.“, „Continue your work“, „All documents“,
„All notes“, „Sign in to see your recent documents and notes.“, „Intelligence“, „Creation“,
„Workspace and marketplace“.

## Folgephasen

VIS-03 App Shell, VIS-04 Mobile, VIS-05 KI-Chat, VIS-06 Bildstudio, VIS-07 Discover/Wissen,
VIS-08 Dokumente/Notizen, VIS-09 Marktplatz, VIS-10 Qualität. Neue Backend-Funktionen
(Gedächtnis, Projekte, Dateien, Sprache, Multi-Provider, Agenten) sind nicht Teil von V10.

## VIS-02.1 ? Premium Visual Polish

Compact hero and composer, refined responsive typography, 44px interactive chips and earlier quick actions. Search/AI explanations remain fully present after quick actions; the privacy notice remains next to the search form. DOM order matches visual and keyboard order. No global tokens, JavaScript, backend or gate changes.
