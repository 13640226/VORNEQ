# R3E Tenant and Identity Contract
Status: DESIGN DRAFT; actual identity schema inventory pending.
Derive tenant identity from actual repository contracts, not assumed owner_id. Preserve account, organization, tenant and ownership boundaries. Validate referential integrity and cross-tenant consistency before and after recovery. Reconcile deleted identities, revoked access, obsolete sessions, tokens and ownership against authoritative continuity evidence. Orphan detection alone is insufficient. Unresolved identity conflicts retain recovery HOLD. Recovery cannot revive revoked authority or create new authority.
References: OD-R3E-13,17,26; CT-R3D2-08.
## Acceptance and scope
Inventory actual identity relations and lifecycle semantics before defining concrete schema mappings. Verify ownership and authorization continuity, including deleted accounts, stale sessions and revoked grants. A structurally consistent restored database can still contain obsolete authority. Unresolved continuity or ownership discrepancies block qualification. Separate public identifiers from internal database keys. CF-R3D2-09; CT-R3E-A-07.
