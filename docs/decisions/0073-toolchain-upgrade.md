# ADR 0073: Python 3.14, Node 26 and current dependencies

- Status: accepted (2026-12-29)
- Date: 2026-12-29
- Requested and approved by the owner
- Amends the version pins of ADR 0036 and ADR 0048

## Context

Dependabot proposed one-line image bumps to Python 3.15 and Node 26. Both failed CI, because a new
Python or Node line also changes CI, `requires-python`, `package.json`, paths in the Dockerfile and
tests. The Python 3.15 image had no usable Django: the build stage downloaded Python 3.13 to satisfy
`requires-python`, and that environment does not work in the runtime stage. `onnxruntime` and
`pyclipper` have no 3.15 wheels yet. Python 3.14 has wheels for both.

## Decision

1. Python 3.14 (`>=3.14,<3.15`) and Node 26 (long-term support since 2026-10-28, until 2029-04-30).
2. `UV_PYTHON_DOWNLOADS=never` in the image build, so a Python that does not match stops the build.
3. Current frontend packages, uv 0.14.0, semgrep 1.190.0 and PostgreSQL 17.12.
4. Dependabot no longer proposes new Python minor or major, or new Node major, image versions. Change
   all pins together instead.

## Not upgraded

- Django stays on 5.2, the long-term support release. 6.1 passed the backend tests but deprecates the
  `EMAIL_*` settings.
- TypeScript stays on 5.9: `typescript-eslint` does not support 7.
- PostgreSQL 18 would need a data migration on every installation.
- cosign 3 and `cosign-installer` 4 change release signing and get their own change.

## Consequences

- Developing needs Node 26. The released image contains no Node.
- `eslint-plugin-react`, `-import` and `-jsx-a11y` do not yet declare ESLint 10, so `npm ci` warns.
  They work through the compatibility layer in `eslint-config-next`; registering them directly would
  lose it.
- Existing installations can move to the `postgres:17.12-alpine` image without migrating data.
