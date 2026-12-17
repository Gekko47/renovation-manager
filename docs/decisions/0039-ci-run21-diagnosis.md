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

## Observed CI outcome after push — run #23

Fix commit `9e52df703f6f8ea4c815d2042674252e8772c3982b6abba76a321b8c02c7d4f3`
was pushed to `main`; new run **#23** (`id 49945832124`, run number 23, created
`2026-12-17T00:55:06Z`, completed `2026-12-17T00:59:26Z`) observed
**failure** with 8/9 jobs `success` (`lint-typecheck-layers`, `test-frontend`,
`schema-check`, `compose-check`, `test-backend`, `security`, `integration`,
`backup-restore`) and only `e2e` failed.

- **Fixed:** `compose-check` (job `153945187881`) and `test-backend`
  (`153945188177`) both passed, confirming the Compose rendered-bind fix; the
  axe-sweep invalid-invite route (previously failing in run #21) passed inside
  `e2e`.
- **Remaining `e2e` failure** (`job 153945187980`, step `Run make e2e`, real
  log): `1) [chromium] › tests/e2e/a-url-import.spec.ts:191:1 › phase 14: URL
  import UI is not exposed to external builder` failed at
  `await expect(page).toHaveURL(/\/account/);` — `Expected pattern: /\/account/`,
  `Received string: "http://localhost:3000/login/"`, timeout 15000ms.
  `19 passed (1.8m)`.

### Iteration 2 root cause — cumulative anonymous DRF throttle

The full Playwright suite runs multiple owner sign-ins plus several external
builder flows, each in a fresh browser context from the same IP. Every fresh
context makes unauthenticated requests through the Next.js proxy: `/api/v1/auth/csrf/`,
`/api/v1/auth/login/`, `/api/v1/auth/me/` (from `useMe` on invitation pages) and
public invitation preview/accept endpoints. These all count toward DRF's
`AnonRateThrottle` scope `anon`, still `60/min` even in `config.settings.test`
(ADR 0037 had raised only `user`).

Local Redis `MONITOR` measurement of a full faithful e2e run (127.6 s, all 20
tests passed) observed **89 anonymous throttle `SET` events total and a peak of
55 anonymous requests in a single 60-second window**, while the authenticated
`user` scope peaked at 975/60s (under its 6000/min test override). CI's test run
was ~15–20% faster (first 14 tests + the 15th `signIn` reached its 15 s timeout
at 00:59:19 vs local first 14 tests taking ~115 s), pushing the same anonymous
burst over 60/min precisely at the 15th test's owner `signIn`. The login POST
returned the DRF 429 envelope (`throttled`), which the login form maps to
"Too many attempts. Please try again later." and leaves the URL at `/login/`.
No product/security change is involved; this is the same cumulative test-only
single-IP artifact recorded for `user` in ADR 0037.

### Iteration 2 fix

- `backend/config/settings/test.py`: raise only the test-stack `anon` scope to
  `6000/min` alongside the existing `user: 6000/min`; production base settings
  remain `anon: 60/min` and `user: 600/min`, and scoped
  `uploads`/`exports`/`imports` plus account service throttles are unchanged.
- `backend/tests/infra/test_throttle_settings.py`: guard test renamed/updated to
  pin production `anon == "60/min"` and `user == "600/min"`, test overrides
  `6000/min` for both, and equality of the scoped rates.
- ADR 0037's decision note is updated to record that the test-only override now
  covers `anon` as well; production and security throttles are not weakened.

Local verification after iteration 2 fix and before push:

- `cd backend && ../.tools/bin/uv run pytest tests/infra/test_throttle_settings.py -q`
  → **1 passed** (pins production `anon=60/min`/`user=600/min`, test
  overrides `anon=6000/min`/`user=6000/min`, scoped rates unchanged).
- `make ci` → **exit 0** — backend **1880 passed, 8 skipped** (145.63s),
  coverage 94.34% overall + required paths gate; frontend **187 passed**
  (25 files); layers 2 kept; register 26/26; security PASS 14/14.
- `make e2e` → **exit 0 — 20 Playwright tests passed (2.2m)**, including
  `a-url-import.spec.ts` builder test.

### Observed CI outcome after iteration 2 push — run #25 (SUCCESS)

Iteration-2 fix commit
`2d88a585ed34605f4516fb18760b17b2947602792cf4d0e95dd947fc2458d4c2` was
pushed to `main`. GitHub Actions run **#25** (`id 50029838239`, `run_number 25`,
event `push`, created `2026-12-17T10:18:15Z`, completed `2026-12-17T10:22:26Z`)
was observed **success** with **all 9 jobs success**:

- `lint-typecheck-layers`, `test-frontend`, `schema-check`, `compose-check`,
  `test-backend`, `security`, `integration`, `backup-restore`, `e2e`.

This is the first fully green pushed run for the Phase 15 tree, observed on the
current `main` head `2d88a58`. Additionally, the scheduled daily run **#24**
(`id 50020232244`, event `schedule`, head `9e52df7`, created
`2026-12-17T09:25:11Z`, completed `2026-12-17T09:31:01Z`) was observed
**success** with all 9 jobs green on the iteration-1 commit, further confirming
that run #23's `e2e` failure was timing-sensitive; run #25 removes the
cumulative anonymous-throttle limitation deterministically for the faster CI
runner.

## Release-tag implications

`phase-15` and `v1.0.0-rc1` were already pushed to `origin` and point at
`deda1b1` (the run #21 failing head). They are **not** moved, deleted or
force-pushed. The green CI fixes are commits on `main` (`9e52df7`, `2d88a58`);
the published release candidate tag therefore predates the CI fixes. Whether
to move/re-create the release-candidate tag or publish a new release tag is
left to the operator and reported honestly in `docs/PROGRESS.md`.
