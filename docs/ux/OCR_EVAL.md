# Reading text from photos: evaluation

**Status: evaluated on 39 real photos on 2026-12-27.** `FEATURE_OCR_IMPORT` stays off by default; the
owner decides when to switch it on.

## Results

39 photos taken in shops with a phone: flooring, carpets, beds and furniture. Most show the product
with a small label somewhere on it. 30 contain a readable product label. A value counts when it is
right as the **first** suggestion.

| Measure | Target (ADR 0056) | Before (Tesseract) | Photos as taken | Closer to the label |
|---|---|---|---|---|
| Price | 80% | at most 4 of 24 | **22 of 24 (92%)** | **23 of 24 (96%)** |
| Name | 70% | at most 4 of 29 | 20 of 29 (69%) | **23 of 29 (79%)** |
| Product code | none | at most 1 of 15 | 12 of 15 | 12 of 15 |

- "Before" counts a value that was read anywhere on the photo, which is more generous.
- "Closer" is the same photos cut to the area around the label, so an estimate, not new photos.
- With all three choices counted, names reach 21 of 29 as taken and 25 of 29 closer.
- **Time:** half of the photos took 5.6 s or less and the slowest 8.9 s, on one processor core of a
  development machine. The target is 5 s on the owner's server, which has not been measured.
- **Memory:** 405 MB at most.
- **In the app:** 16 of the photos were also read through the product form in a browser. 15 prices were
  right, and it took 8 to 10 s from tap to answer while other tests were running.

## Limits of this evaluation

- The rules were improved with these same photos, and most labels come from one shop. Expect lower
  results in other shops until more photos have been tried.
- No business cards were in the set. The store form has only been tried with made-up text.
- What still goes wrong: reflections over the digits, tiny print from a distance, and a capital I read
  as 1 in codes.

## How to repeat it

1. Put photos in `.photos/`. Git and image builds ignore that folder; never commit photos.
2. Run the command in [Operations](../OPERATIONS.md) section 12. It prints the suggestions for each
   photo and saves nothing.
3. Count a value as correct only if it could be used without editing.

## Sorting many photos (ADR 0070)

The same 39 photos were sorted against a made-up list of 9 items:

- They became 32 products. Photos of one product were joined correctly, also when taken an hour apart, and so
  was a close-up of a label with the photo of the whole product.
- Of the photos with several products, one was split into both of its products and one into 4 of its 6.
- A close-up at 2.7 times the size matched on 44 points. Photos of different products matched on at most 17,
  except lookalikes standing side by side, which is why different labels are never joined.
- Some misread names still looked certain, so the names on the list need a glance before saving.
- Comparing one photo with the three before it took 1.9 s and 314 MB at most.

The rules were tuned on these photos too, so expect more questions in other shops.
