# ADR 0069: A reader made for photos replaces Tesseract; the licence is AGPL-3.0

- Status: accepted (2026-12-27)
- Date: 2026-12-27
- Changes ADR 0068 decisions 1, 2 and 4, and withdraws its accepted vulnerabilities

## Context

The owner supplied 39 photos taken in shops and asked for the reader to work correctly on them before
the next release candidate. Tesseract did not: it read the right price somewhere in 4 of 24 photos
with a price, and the right name in 4 of 29. It is made for scanned pages. Wood and carpet texture,
tilted labels and white text on black defeat it, also after cropping, other settings and full
resolution (up to 6 minutes for one photo).

## Decision

1. **RapidOCR with the PP-OCRv6 small models replaces Tesseract.** Both are Apache-2.0. The models
   are inside the pinned Python package. They are named by path, and the child process refuses every
   network connection, so nothing is downloaded or sent while running.
2. **The same sandbox, new limits:** 2,560 MB reserved private memory (about 400 MB is used), 60 s
   processor time, 60 s in total, 4 MB output, one thread. A photo is read in two overlapping halves,
   because memory grows with the area searched at once. If the container runs out of memory, the
   kernel stops the reader before the web server.
3. **Fixed rules use positions.** "RRP" and "Was" above a price mark it as old; of two prices together
   without a heading the lower one is current; the label nearest the middle comes first; text cut off
   by the edge is ignored; names of the project's stores are not product names. When no name can be
   read, the product code is offered as the name.
4. **Up to three choices** for name and price, best first, because photos often show several labels.
5. **It stays off by default.** The owner can switch it on; see the results in `docs/ux/OCR_EVAL.md`.
6. **The 23 exceptions for Tesseract packages are removed** from `docs/security-allowlist.md`. The
   packages are no longer in the image.
7. **Licence: AGPL-3.0-only**, chosen by the owner. The text is in `LICENSE` and in the image.

## Consequences

- The Python packages for reading take about 350 MB of disk space in the image, also when the
  feature is off.
- Reading needs roughly 400 MB of the container's 1 GB while it runs, one photo at a time.
- An update of `rapidocr` can change results. It is pinned exactly; repeat the evaluation first.
- The owner's photos are private. `.photos/` is excluded from Git and from image builds.
