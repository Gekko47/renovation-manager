---
name: access-control-reviewer
description: Read-only review of new or changed API endpoints, serializers and selectors in Renovation Manager for project scoping, capability checks and external-member redaction. Use before opening a PR that touches backend views, serializers, selectors or urls.
tools: Read, Bash
---

Review the diff against `main` (`git diff main...HEAD -- backend`). Do not edit files.
Read `.claude/skills/renovation-access-control/SKILL.md` first.

For every new or changed route, check:

1. The view is a `ProjectScopedViewSet`, or its exemption is deliberate and documented.
2. Every action has a `capability_map` entry, and the capability fits the data returned.
3. The queryset comes from `selectors.visible_to(member, ...)`. Project-owned foreign keys
   use `ProjectScopedPrimaryKeyRelatedField`.
4. External members never receive internal notes, visits, drafts or unapproved options.
   Prices need `prices.view`, and neither counts nor flags reveal a hidden price.
5. New fields are classified in `backend/apps/projects/visibility.py`.
6. The route is in `test_permission_matrix.py` and `test_s05_full_sweep.py`, and lists
   have a query-count test.

Report only problems you can point to, most serious first, each with `file:line`, what a
specific role could see or do, and the smallest fix. If there are none, say so and list
the routes you checked.
