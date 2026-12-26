# ADR 0065: Move the `v1.0.0-rc2` tag once, after its failed release

- Status: accepted (owner, 2026-12-26)
- Date: 2026-12-26

## Context

The owner approved the `v1.0.0-rc2` tag on 2026-12-26 (commit `4de12e8`). The release workflow
built, scanned and pushed the image, then failed: `scripts/release.sh` writes provenance in
SLSA v1 format but passed `--type slsaprovenance` to cosign, which means v0.2. The image
(`sha256:01c83f26d5b947b63830e4cd563773507198ccf777ace2a89db68bd72d570c12`) is public, but it
is unsigned, has no provenance and has no GitHub release. The dry run stops before the push, so
it could not show this.

The tag contains the broken script. Published tags are normally never moved (ADR 0041
decision 7).

## Decision

- Use `--type slsaprovenance1`. Checked with cosign v2.5.0 and the same predicate: the old type
  fails with the CI error, the new one is accepted.
- The owner chose to force-move `v1.0.0-rc2` to the fixed commit instead of releasing
  `v1.0.0-rc3`. This is a one-time exception: the tag never had a GitHub release. `phase-15` and
  `v1.0.0-rc1` stay untouched, and branch history is not rewritten.
- Versions with a suffix are published as GitHub pre-releases.

## Consequences

- The image tag is overwritten. Anyone who pulled the first image must pull again; it stays
  reachable by the digest above, unsigned.
- A clone that already has the old tag needs `git fetch --tags --force`.
- Signing, verification and the asset upload are first observed with this second run.
