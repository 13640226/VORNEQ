# Reconciled findings and limitations

Baseline: `39dcbf4e3b0b514b97476b69b72017331614732d` | 2026-12-13 | DESIGN ONLY

| Finding | Classification | Decision / source |
|---|---|---|
| Historical PHIL IDs | CONFIRMED | V4.1 has 15, V4.0 13, V3.1 10; preserve |
| Hardcoded 11 cards | CONFIRMED | `_apps.html`, `_music_foundation.html`; migration to composition, not 11 manifests |
| Search-only behavior | CONFIRMED | `_hero.html` already explicit and gated Chat/history; UX confusion hypothesis, not measured |
| Composer user disappointment | HYPOTHESIS | Require task-based usability research |
| Command Palette absent | WITHDRAWN | shell.js and browser suite exist |
| No Presentation tests | WITHDRAWN | 13 + 30 definitions and 108 matrix cases exist |
| Music mismatch | CONFIRMED source distinction / INFERRED UX risk | dual Foundation and gated preview intentional |
| One music gate sufficient | WITHDRAWN | both gates required |
| Library independent app | NOT_VERIFIED | filtered Knowledge destination, no manifest in inspected inventory |
| Discover manifest substitution | CONFIRMED mismatch | manifest home vs card discover |
| Voice group mismatch | CONFIRMED | creative template vs intelligence declaration; not automatically a bug |
| Theme discoverability | CONFIRMED source / DESIGN_DECISION | header exposes 3, 7 palettes + system; test actual contrast |
| Brand drift | HYPOTHESIS | separate corporate/product expression permitted; actual signposting usability untested |
| God module from counts | WITHDRAWN | dependency graph required |
| Arbitrary scaling thresholds/timelines | WITHDRAWN | measured budgets needed |
| All principles unimplemented | WITHDRAWN | some mapped source/test evidence; full implementation unqualified |
| All operational F01–03 open | NOT_VERIFIED | residual #820 HOLD confirmed, individual closure not exhaustively assessed |
| Worker suspended | CONFIRMED control plane | Render read-only service status |
| Model retirement | CONFIRMED provider docs | actual configured model unknown |
| Dead CSS / live parity / WCAG | NOT_VERIFIED | static extraction not browser evidence |

Sources: use pinned paths and hashes in SOURCE_EVIDENCE.yaml, DEPENDENCY_AUDIT.yaml, TEST_INVENTORY.yaml. Classification CONFIRMED is limited to observed source/metadata, not behavior qualification.
