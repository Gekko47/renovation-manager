# Reading text from photos: evaluation

**Status: not evaluated on real photos.** `FEATURE_OCR_IMPORT` stays off by default until it is.

## Targets (ADR 0056)

| Measure | Target | Result |
|---|---|---|
| Price tags with a usable price | 80% | Not measured |
| Product labels with a usable name | 70% | Not measured |
| Half of the photos answered within | 5 s, on the owner's server | Not measured |

## What was tried (2026-12-27)

Three labels drawn by a computer, on a development machine: every expected value was found, each in
about 0.4 s with about 54 MB of memory. This shows that the route works. It says nothing about
glare, angles, handwriting or small print.

## How to evaluate

1. Collect about 30 photos: 10 price tags, 10 product labels, 10 business cards. Do not commit them.
2. Run the command in [Operations](../OPERATIONS.md) section 12. It prints the suggestions for each
   photo and saves nothing.
3. Count a photo as correct only if the value could be used without editing. Fill in the table.
