# Identity and ownership inventory

Pinned parent 0fe59494c29042c4385be85f552ac8d0656ffe5f. Source discovery only; complete lifecycle review pending.

| Source | Blob | Definitions observed |
|---|---|---|
| apps/core/models.py | 678e1e233831f21023fa98e21ce2f73eb7547fb9 | Reputation, ReputationHistory, ContextualReputation, QualitySignal, ScoringPolicy, ContextualReputationEvent, Entitlement, Artifact, ArtifactBinding |
| apps/profiles/models.py | bba43cf6a82080175ff5ee0dc524aa001e80b09b | UserProfile |
| apps/ai_core/conversations/repository.py | 14888615a7ce14a7baaf8713d02565e8b12b9656 | ConversationNotFound |
| apps/music_studio/models.py | 42922c7c99704c5b3db309a66c9684acf4905e2f | MusicProject, MusicScoreVersion, MusicArtifact, MusicAudioAsset, MusicAudioChunk |
| docs/adr/015-social-auth-and-account-linking-policy.md | fa2d366afe3513406de38064b49abdd6627765aa | Policy / repository source |

TI-REQ-01–04: distinguish user identity, ownership, tenant scope and session validity. Require independent evidence of deletion and revocation continuity before restored admission. No organization-wide tenant model inferred from user ownership. Session/token implementation inventory and individual historical source mapping remain pending. All tests NOT_RUN. Both holds preserved; NO_GO.
