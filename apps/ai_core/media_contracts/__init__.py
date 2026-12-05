"""MM-01-FIX shared multimodal contracts (offline, synthetic, no schema).

Modules:
  pricing       PricingUnit, PricingComponent, total_cost, settle
  tariff        TariffVersion (immutable, digest-pinned), require_usable
  capability    CapabilityContract V2, InputSlot, ExecutionClass
  catalog       17 V2 contracts, offline REGISTRY_V2, synthetic tariffs
  identity      canonical JSON, content fingerprint, IdempotencyKey, classify
  rights        RightsGrant, VoiceConsent, CatalogVoice
  text_policy   Unicode policy compatible with Persian text
  fin12_states  pure FIN12 job state machine
  evaluate      evaluate_v2: synthetic quote; nothing executed or persisted

MM-01 ``multimodal_lab.run_mock`` is unchanged and remains the sealed V1 contract.
Nothing here performs external dispatch, ledger writes or persistence.
"""
