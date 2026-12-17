# ADR 0039 — GitHub CI run #21 diagnosis and fix

Status: Accepted (2026-12-17).
Scope: GitHub Actions CI run #21 (`id 49938703249`, `run_number 21`) on `main`
head `deda1b1ac2eb4b9941eb17216e8559017757e1ecb0c20eac052e33585800f82f`
(commit `deda1b1`, lightweight tags `phase-15` and `v1.0.0-rc1`), conclusion
`failure`. Evidence source: real GitHub Actions job logs retrieved through the
GitHub MCP Actions tools (`actions_list`, `actions_get`, `get_job_logs`); the
`gh` CLI is not installed in this environment, so no command output was
fabricated.

## Observed failure

Run #21 was created `2026-12-17T00:10:16Z` and completed
`2026-12-17T00:14:58Z`. It had 9 jobs: 6 succeeded
(`lint-typecheck-layers`, `test-frontend`, `schema-check`, `integration`,
`backup-restore`, `security`) and 3 failed:

| Job | Job ID | Failing step | Observed log result |
|---|---|---|---|
| `compose-check` | `153920793631` | `Run make test-infra` | `FAILED tests/infra/test_compose_render.py::test_s22_compose_overrides_render_when_docker_available - AssertionError: backend`; `1 failed, 14 passed in 1.60s` |
| `test-backend` | `153920793652` | `Run make test-backend` | Same `test_s22_compose_overrides_render_when_docker_available` failure; `1 failed, 1885 passed, 2 skipped in 152.66s` (coverage still `94.35%`, above the 85% gate) |
| `e2e` | `153920793638` | `Run make e2e` | `1) [chromium] › tests/e2e/a-axe-sweep.spec.ts:511:1 › phase 15 axe sweep: public routes desktop + 360px, healthz › invite invalid token` — strict-mode locator violation; `1 failed`, `19 passed (2.1m)` |

Real log excerpts (verbatim from the failed job logs):

`compose-check` and `test-backend`:

```
___________ test_s22_compose_overrides_render_when_docker_available ____________

    def test_s22_compose_overrides_render_when_docker_available() -> None:
    ...
        for name in ("backend", "worker"):
            volumes = media["services"][name].get("volumes") or []
            assert len(volumes) == 1, name
            volume = volumes[0]
            assert volume.get("type") == "bind", name
            assert volume.get("source") == "/srv/renovation-media-placeholder", name
            assert volume.get("target") == "/data/media", name
>           assert (volume.get("bind") or {}).get("create_host_path") is False, name
E           AssertionError: backend
E           assert None is False
E            +  where None = <built-in method get of dict object at 0x7f22e8f6d580>('create_host_path')
E            +    where <built-in method get of dict object at 0x7f22e8f6d580> = ({} or {}).get
E            +      where {} = <built-in method get of dict object at 0x7f22e8f6f2c0>('bind')
E            +        where <built-in method get of dict object at 0x7f22e8f6f2c0> = {'type': 'bind', 'source': '/srv/renovation-media-placeholder', 'target': '/data/media', 'bind': {}}.get

tests/infra/test_compose_render.py:614: AssertionError
FAILED tests/infra/test_compose_render.py::test_s22_compose_overrides_render_when_docker_available - AssertionError: backend
1 failed, 14 passed in 1.60s
```

`e2e`:

```
  1) [chromium] › tests/e2e/a-axe-sweep.spec.ts:511:1 › phase 15 axe sweep: public routes desktop + 360px, healthz › invite invalid token

    Error: expect(locator).toBeVisible() failed

    Locator: getByRole('alert')
    Expected: visible
    Error: strict mode violation: getByRole('alert') resolved to 2 elements:
        1) <p role="alert" class="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-800">Invitation link is invalid or expired.</p> aka getByText('Invitation link is invalid or')
        2) <div role="alert" aria-live="assertive" id="__next-route-announcer__"></div> aka locator('[id="__next-route-announcer__"]')

      178 |     path: "/invite/not-a-real-invitation-token",
      179 |     ready: async (page) => {
    > 180 |       await expect(page.getByRole("alert")).toBeVisible();
          |                                             ^
      181 |     },
      182 |   },
```

## Root causes

1. **Compose rendered-JSON version difference (`compose-check` and `test-backend`).**
   `deploy/examples/compose.media-bind.example.yaml` declares
   `bind: { create_host_path: false }` for `backend` and `worker`, and the raw YAML
   assertion in `test_compose_render.py` (`assert volume["bind"] == {"create_host_path": False}`)
   already pins that source invariant. The rendered-JSON assertion additionally
   required `docker compose config --format json` to include the explicit
   `create_host_path` key. Local Docker Compose v5.8.1 renders
   `"bind": {"create_host_path": false}`, but the CI runner's Docker Compose
   serialises the same false value as an empty bind map (`"bind": {}`). The
   configuration was correct; the test over-specified a Compose serialization
   detail, so the test passed locally and failed on CI.
2. **Playwright strict-mode collision with Next.js route announcer (`e2e`).**
   The invalid-invite route readiness check used an unfiltered
   `page.getByRole("alert")`. The page correctly renders the error alert
   (`<p role="alert">Invitation link is invalid or expired.</p>`), but Next.js
   also mounts an empty route announcer
   (`<div role="alert" aria-live="assertive" id="__next-route-announcer__">`),
   so strict mode resolved two elements. This is a test locator defect, not a
   product or accessibility defect; whether the announcer is present depends on
   runtime navigation/hydration timing.

## Fix

- `backend/tests/infra/test_compose_render.py`: the rendered-output check now
  accepts either explicit `{"create_host_path": False}` or an elided empty
  `bind: {}` (Compose serialization), rejects any other bind key, and still
  rejects `create_host_path: True`. The exact raw-YAML assertion is unchanged,
  so the fail-closed source requirement (`create_host_path: false`) remains
  pinned and the rendered configuration can never enable host-path creation.
- `frontend/tests/e2e/a-axe-sweep.spec.ts`: filter the `alert` role by the
  page error text `"Invitation link is invalid or expired."`, still asserting
  visible `role="alert"` while excluding Next.js's empty route announcer.

No test, coverage gate, security check, retry or sleep was weakened or added.

## Local verification (2026-12-17, before push)

- Pre-fix assertion reproduced with the exact CI rendered shape
  `{'type': 'bind', 'source': '/srv/renovation-media-placeholder', 'target': '/data/media', 'bind': {}}`:
  `AssertionError` (`None is False`). Post-fix logic accepts both that shape
  and `{'create_host_path': False}`, and rejects `{'create_host_path': True}`.
- `make test-infra` → **15 passed** both with local Compose v5.8.1 output and
  with a simulated CI Compose JSON output (bind map elided), using the same
  make target.
- `make ci` → **exit 0** — backend **1880 passed, 8 skipped** (137.59s);
  coverage **94.34%** overall (gate ≥85%) and required paths ≥95% gate passed;
  frontend **187 passed** (25 files); layers 2 kept; register 26/26; schema,
  compose, production, migrations checks clean; `make security` result PASS
  with 14/14 allowlist entries matched.
- `make e2e` → **exit 0** — **20 Playwright tests passed (2.2m)**, including
  both `a-axe-sweep.spec.ts` tests (public routes incl. invite invalid token,
  and all authenticated project routes at desktop + 360px); teardown removed
  the e2e containers and network.

## Observed CI outcome after push

PENDING — to be updated with the new run ID, head SHA, observation time and
conclusion after pushing `main` and observing the resulting run.

## Release-tag implications

`phase-15` and `v1.0.0-rc1` were already pushed to `origin` and point at
`deda1b1` (the run #21 failing head). They are **not** moved, deleted or
force-pushed. The fix is a new commit on `main`; the published release
candidate tag therefore predates this CI fix. Whether to move/re-create the
release-candidate tag or publish a new release tag is left to the operator and
reported honestly in `docs/PROGRESS.md`.
