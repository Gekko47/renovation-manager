# ADR 0057 — Image upload formats and HEIC policy

Status: Accepted (2026-12-19).

## Context

Decision-log C7 asks whether to add HEIC for iPhone support if security allows,
or to keep JPEG/PNG/WebP and add an iPhone conversion flow. ADR 0041 and the
current S28 control enforce an image-only magic-byte allowlist of **JPEG, PNG
and WebP** and reject HEIC/HEIF, SVG, HTML, PDF and archives. The image decode/
re-encode sandbox uses Pillow and does not include a HEIC decoder. Adding a
decoder would expand the hostile-image parser surface and supply-chain/
packaging footprint and requires an S28 amendment and security tests.

On 2026-12-19 the owner approved the plan’s recommended HEIC policy (owner
decision 3).

## Decision

Keep the current image-only policy in the UX revision:

- Uploads continue to accept **JPEG, PNG and WebP only**, magic-byte verified
  and re-encoded in the sandbox; HEIC/HEIF remains rejected per S28 and ADR
  0041. Do not add a HEIC decoder or weaken the allowlist.
- File inputs accept JPEG/PNG/WebP; the in-app camera captures a JPEG-compatible
  frame and uploads that. On iOS, users convert/share as JPEG through the
  system picker or use the in-app camera; document this iPhone conversion flow
  in `docs/UX_GUIDE.md`, `docs/HANDOVER.md` and U5/U7/U10 operator/testing
  notes, including the HTTPS requirement for the in-app camera.
- Adding HEIC is deferred follow-up. It requires a separate ADR and spike for
  decoder support, an S28 amendment, image/scanner/hostile-input tests, sandbox/
  memory review, supply-chain/SBOM/Trivy review and owner approval; it is not
  scheduled by the UX plan.

## Consequences

- No allowlist, decoder, Compose or image change is made by this decision; S28
  and media tests remain as-is.
- U5/U7/U10 display the accepted formats and iPhone conversion guidance; no
  claim is made that HEIC uploads work.
- If HEIC is later requested, a new ADR must cite this decision and update both
  register tables/checker/self-tests only if the control wording changes, in
  lockstep with the decoder tests.
