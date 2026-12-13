# Music Studio semantic reconciliation

Baseline: `39dcbf4e3b0b514b97476b69b72017331614732d` | 2026-12-13 | DESIGN ONLY

Existing declarations `ui.music.core_v2` and `ui.music.studio` are FOUNDATION, orders 50/51; no adapters or destinations. They represent engine/service foundations and remain noninteractive. `music-studio` manifest is separate, authenticated, route `music_studio:list`, prefix `music/`, order 40. Registration requires **both** `VORNEQ_MUSIC_STUDIO_ENABLED is True` AND `VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED is True`. Snapshot marks manifest RESTRICTED_PREVIEW. Actual account admission and domain authorization remain independent. Do not remove either gate, add a direct URL, conflate registration with runtime capability, or promote hardware/playback/DSP claims.

Candidate: preserve foundation labels and clarify meaning; a separately named workspace entry may be shown only when the existing manifest presentation is offered. A preview status notice belongs on the existing authorized page if required; no new public route in A-R1.

Tests: `test_real_music_entries_are_foundation_without_destination`, `test_music_foundation_is_inside_creative_not_a_link`, `test_music_rows_4`. Require four flag combinations plus auth, direct destination denial, revoked authorization, no generation/export side effects on navigation.

Sources: [manifest](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/apps/music_studio/vorneq_app.py), [snapshot](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/apps/platform_shell/presentation/snapshot.py), [foundation template](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/templates/home/v10/_music_foundation.html).
