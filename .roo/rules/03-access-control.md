# Access control and redaction (always on, §5)
Every endpoint: authenticated, project-scoped, capability declared, external
redaction considered.
Default deny IsAuthenticated; public set exactly §5.3 (auth csrf/login/mfa/reset,
invitation token GET/accept from Phase 2, health live/ready) asserted by registry
test. Resources under /api/v1/projects/{pid}/… via ProjectScopedViewSet,
querysets from visible_to(member). Every viewset declares capability_map
(missing = system-check error); capabilities only in projects/capabilities.py
(§5.1). Error policy: anonymous 401; no active membership/wrong project/
hidden-from-role 404; visible but lacking capability 403. Serializers explicit
fields never __all__; project-owned FKs use ProjectScopedPrimaryKeyRelatedField
(scan test fails plain fields); project/created_by/service-controlled
status/flags/roles read-only; services also verify same-project parents.
Membership read from DB every request, never cached; revoke/expiry denies next
request (S10).
External (builder/viewer §5.2): projects/visibility.py INTERNAL_ONLY_FIELDS
(internal_notes) + explicit PRICE_FIELDS; guard test introspects every
serializer — fields containing price|cost|amount|total|budget must be classified,
*notes* fields other than shareable description/installation_notes/technical_notes
must be internal-only; classify new fields in same change. Visibility status-based
via workflow.EXTERNAL_VISIBLE, never import higher layer. Extend permission-matrix
test (backend/tests/security/test_permission_matrix.py) every phase: every route ×
owner/editor/builder/viewer/anonymous/non-member/revoked/expired. Security tests
named test_sNN_… (docs/SECURITY.md §11.2); S02-S05,S09,S10,S18 from Phase 2.
