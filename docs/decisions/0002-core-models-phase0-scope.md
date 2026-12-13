# 0002 — Core models: UUID/timestamp only in Phase 0

Context: Plan Phase 0 lists ProjectOwnedModel/ArchivableModel now, but projects app is layer 3 (Phase 2); core (layer 0) referencing Project would invert layering (plan 3.3).
Decision: Ship only `UUIDModel` + `TimestampedModel` in core in Phase 0. Defer project-owned/archivable bases to Phase 2 when `projects` exists.
Consequence: Phase 2 adds those bases (likely in projects or core with lazy FK string) without breaking import-linter layers.
