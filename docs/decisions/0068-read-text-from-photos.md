# ADR 0068: Reading text from photos

- Status: accepted (2026-12-27)
- Date: 2026-12-27
- Implements ADR 0056 and completion plan phase R7; changes ADR 0056 in the points marked *changed*

## Context

ADR 0056 approved suggestions read from labels, price tags and business cards. Building it showed
that several approved parts add risk or work without helping the person at the shelf.

## Decision

1. **One switch, `FEATURE_OCR_IMPORT`, off by default.** *Changed:* there is no `OCR_BACKEND` and no
   remote text service. Photos are only read on this server, by Tesseract with English data in the
   app image. S48 therefore requires that nobody can supply an address or a language, instead of
   describing a service address. A remote service would need its own decision.
2. **No new container.** The existing worker reads one photo at a time, from the re-encoded
   1,600 px copy. The child process sees no app settings and has limits: 384 MB address space, 15 s
   processor time, 20 s in total, 4 MB output, one thread. A failed reading is not repeated by
   itself; the person can tap again.
3. **Two targets**, `product` and `store`. *Changed:* price tags and product labels are one target,
   because most labels show both.
4. **Only suggestions are stored:** field values, the line each came from and a confidence.
   *Changed:* the full text and word positions are never stored.
5. **The photo that is read is a temporary copy.** The browser uploads it unlinked and private, asks
   for the text, and deletes it. Deleting clears the suggestions in the same transaction. Saving the
   form uploads the photo in the usual way, so the offline queue did not have to change. A copy left
   behind, for example when the browser closes, stays under Files. Its suggestions are cleared after
   7 days.
6. **Nothing is filled in or saved without a tap.** Values below 70% confidence are marked "Hard to
   read". Queued products are never read automatically.
7. **One audit event,** `ocr.requested`, without any text. *Changed:* no events for the result,
   because it changes no record.
8. **The rules are fixed patterns,** no language model. An amount without a currency sign is
   suggested without a currency. `$` never sets a currency, because many countries use it.

## Consequences

- The photo is uploaded twice when it is read and then saved. It is reduced to 1,600 px first.
- **Accuracy on real photos is not known.** Only computer-drawn labels were tried. The switch stays
  off until about 30 real photos have been checked with `manage.py ocr_try`; see
  `docs/ux/OCR_EVAL.md`.
- The app image gets larger, and its Tesseract packages are part of the vulnerability scan.
- **Known vulnerabilities accepted by the owner (2026-12-27).** Tesseract and the packages it brings
  in had 23 findings (1 critical, 22 high) without a Debian 13 fix. They are in the image even while
  the switch is off. Each advisory was read: they need a crafted language file, crafted XML, a curl
  or tiffcrop command, or a hostile display server, and a photo leads to none of these. Each has its
  own row in `docs/security-allowlist.md`, expiring 2027-01-15. The scan fails again on that date
  unless they are fixed or reviewed again. A separate image with text reading was considered and
  rejected, because it would mean two images to maintain and choose between.
- Reading photos must keep passing only the re-encoded JPEG under a fixed local file name, with the
  packaged English data. Changing that makes these reasons invalid.
