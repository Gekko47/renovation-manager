# ADR 0065: Release `v1.0.0-rc3` instead of repeating `v1.0.0-rc2`

- Status: accepted when the owner pushes the `v1.0.0-rc3` tag
- Date: 2026-12-26

## Context

The owner approved the `v1.0.0-rc2` tag on 2026-12-26 (commit `4de12e8`). The release workflow
built, scanned and pushed the image, then failed: `scripts/release.sh` writes provenance in
SLSA v1 format but passed `--type slsaprovenance` to cosign, which means v0.2. The image
(`sha256:01c83f26d5b947b63830e4cd563773507198ccf777ace2a89db68bd72d570c12`) is public, but it
is unsigned, has no provenance and has no GitHub release. The dry run stops before the push, so
it could not show this.

The tag contains the broken script, and published tags are never moved (ADR 0041 decision 7).

## Decision

- Use `--type slsaprovenance1`. Checked with cosign v2.5.0 and the same predicate: the old type
  fails with the CI error, the new one is accepted.
- The next release is `v1.0.0-rc3`. The `v1.0.0-rc2` tag and image stay as they are.
- Versions with a suffix are published as GitHub pre-releases.

## Consequences

Older documents that name `v1.0.0-rc2` as the next release are history. Signing, verification
and the asset upload have still not run and are first observed with `v1.0.0-rc3`.
