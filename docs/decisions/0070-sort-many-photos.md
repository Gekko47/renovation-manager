# ADR 0070: Many photos are sorted into items and alternatives, and a person confirms

- Status: accepted (2026-12-27)
- Date: 2026-12-27
- Extends ADR 0068 and ADR 0069; requested by the owner for a release after `v1.0.0-rc3`

## Context

Reading one photo takes about 5 seconds, and faster settings read fewer prices and names correctly.
The owner asked to take all photos first, live or from the gallery, and let the app work out what
they show: which item each product belongs to, which close-up belongs to which photo of the whole
product, and whether a photo shows several products. When it is unsure, it should ask, with the
likeliest answers first.

## Decision

1. **Photos wait on one list per project, "Many photos" on the Add product page.** The existing worker
   reads them one after the other. The user can leave the page. At most 100 photos wait at a time.
2. **The app proposes; a person confirms.** No product, price or link exists before that. This keeps S47
   unchanged and leaves no wrong products behind. Everything that fits together is confirmed with
   one button. A new alternative is created at that moment.
3. **Photos of one product are put together** by the same product code, the same name and price, the
   same picture (at least 25 matching points between a close-up and one of the 3 photos before it),
   or the same moment (15 seconds) when only one of them has a label. Two different labels are never
   joined because of their looks.
4. **A photo is split into several products** only when it shows a row of labels of similar size, each with
   its own name and price. The user then places each one.
5. **The kind of product** (about 45, such as flooring, sofa or paint) comes from words on the label.
   Places are ordered by: known product code, known name, kind that fits the item, what the user said
   they were looking for, and photos taken just before and after.
6. **The app asks** when a photo shows several products, when it is not certain that photos show the same
   product, when no place is clearly ahead, or when the name is hard to read.
7. **It uses the same switch and limits.** `FEATURE_OCR_IMPORT` also covers this. Matching pictures runs in the
   same kind of child process as reading: no network, limited memory and time. Text is
   cleared when a photo is sorted or deleted, and after 7 days. The photo then waits to be sorted by eye.
8. **Uploads go from 60 to 300 an hour per user**, because one trip can be more than 60 photos. Adding to the
   list has its own limit of 300 an hour.

## A decision model later

`rank_places` in `backend/apps/sorting/ranking.py` is the only function to replace. It gets plain data,
writes nothing and returns places with a score and a reason.

Tried on the owner's 39 photos on this development machine, outside the app:

| Option | Result |
|---|---|
| SigLIP 2 base, image part (Apache-2.0, 95 MB, 0.4 s a photo) | Right kind first for 18 of 39 photos, and in the first three for 30 of 39. Good for photos without a label, weaker than the words on a label |
| MobileCLIP | Not tried further: its licence for the models is restrictive |
| Larger local models | Not tried. They need a stronger server |
| Models in the cloud | Not allowed: photos do not leave the server |

**Not included now.** The fixed rules decide most photos with a label, explain themselves and need no extra
memory. A model is worth adding as a second opinion for photos without a label. The photos a
household has already confirmed can show whether it helps.

## Consequences

- A misread name can still look certain. The list says so, and shows the photo beside each name.
- Lookalike products next to each other can match by picture, so their labels decide.
- The kinds are English words. Labels in other languages lead to a question, not a wrong place.
- One additive migration, one new app `sorting`, and no new service or page address.
