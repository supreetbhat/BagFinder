# Accuracy results

How often the right bag is found. Every photo plays the search once and is hidden from the stored photos.
Test photos: CO3Dv2 by Meta (CC BY-NC 4.0), 3 photos per bag. Repeat with `scripts/run_accuracy.py`.

## 2026-12-24: first measurement

| Model | Photos | Bags | Searches | Top 1 | Top 5 |
|---|---|---|---|---|---|
| SigLIP 2 | normal | 500 | 1500 | 82.3% | 95.2% |
| SigLIP 2 | normal | 488 | 1464 | 82.0% | 95.2% |
| SigLIP 2 | background removed | 488 | 1464 | 58.0% | 75.8% |
| Multilingual CLIP | normal | 500 | 1500 | 63.7% | 82.5% |
| Multilingual CLIP | normal | 488 | 1464 | 63.3% | 82.4% |
| Multilingual CLIP | background removed | 488 | 1464 | 39.5% | 58.9% |

The 488 rows leave out 12 bags whose background cannot be removed (empty mask).

**Speed on an M4 Pro:** about 26 ms to embed a photo with SigLIP 2, about 0.15 ms to rank.

**How to read this**
- Normal photos are too easy: every bag has its own video, so its 3 photos share a background, while other bags usually have a different one. The model can recognise the place and not only the bag.
- Background removed is partly too hard: some cut-outs are ragged.
- Bags that fill less than 15% of the photo are found about 60% of the time, larger ones 76-79% (SigLIP 2, background removed).

**Measured later, see below:** German and English descriptions, photo and text together. **Still not measured:** photos taken in two different places.

## 2026-12-24: does a close-up help?

Photos cut to a square around the bag with a 5% margin, using the CO3D masks. Same 488 bags and 1464 searches.

| Model | Photos | Top 1 | Top 5 | Top 5 before |
|---|---|---|---|---|
| SigLIP 2 | close-up, background removed | 57.2% | 77.8% | 75.8% |
| SigLIP 2 | close-up, background kept | 79.5% | 93.8% | 95.2% |
| Multilingual CLIP | close-up, background removed | 40.6% | 60.7% | 58.9% |
| Multilingual CLIP | close-up, background kept | 60.8% | 81.6% | 82.4% |

**Conclusion:** cropping makes little difference (about 2 points up without background, about 1 point down with it). It does not explain most of the failures.

## 2026-12-24: does searching fewer bags help? (the lost-date rule)

SigLIP 2, right bag in the top 5. For each search, the right bag plus a random choice of other bags.

| Bags searched | Background removed | Normal photos |
|---|---|---|
| 488 | 75.8% | 95.2% |
| 200 | 82.2% | 97.7% |
| 100 | 86.9% | 98.7% |
| 50 | 91.1% | 99.5% |
| 20 | 96.0% | 99.9% |

**Conclusion:** yes. Searching fewer bags helps much more than cropping. This assumes the date is right, because a wrong date hides the bag completely.

## 2026-12-24: descriptions, first try with 5 bags

Place of the right bag among all bags (500 normal, 488 with background removed). Descriptions are in `eval/descriptions.json`:
English by Supreet, German translated by Claude. Repeat with `scripts/test_descriptions.py`.

| Search (right bag in the top 5) | Normal | Background removed |
|---|---|---|
| SigLIP 2, English text only | 3 of 5 | 4 of 5 |
| SigLIP 2, German text only | 4 of 5 | 2 of 5 |
| Multilingual CLIP, English text only | 1 of 5 | 1 of 5 |
| Multilingual CLIP, German text only | 1 of 5 | 2 of 5 |
| SigLIP 2, photo only | 5 of 5 | 4 of 5 |
| SigLIP 2, both: mixed embeddings | 5 of 5 | 4 of 5 |
| SigLIP 2, both: photo + 3 x text | 5 of 5 | 5 of 5 |
| SigLIP 2, both: combined places | 5 of 5 | 4 of 5 |

**Limits:** 5 bags are far too few to choose how to combine photo and text, or to compare German with English.
The descriptions were written while looking at the photo, not from memory.

## 2026-12-25: 5 new descriptions, and how much weight the text gets

Bags 6-10, not used before. The weights came from bags 1-5, so only the new bags are a fair test of them.
English by Supreet, German translated by Claude. "Mixed embeddings" is the same as photo + 1 x text.

| Search, new bags 6-10 (right bag in the top 5) | Normal | Background removed |
|---|---|---|
| SigLIP 2, English text only | 4 of 5 | 2 of 5 |
| SigLIP 2, German text only | 3 of 5 | 2 of 5 |
| Multilingual CLIP, English text only | 2 of 5 | 1 of 5 |
| Multilingual CLIP, German text only | 2 of 5 | 1 of 5 |
| SigLIP 2, photo only | 4 of 5 | 4 of 5 |
| SigLIP 2, both: photo + 1 x text | 5 of 5 | 4 of 5 |
| SigLIP 2, both: photo + 2 x text | 5 of 5 | 4 of 5 |
| SigLIP 2, both: photo + 3 x text | 5 of 5 | 4 of 5 |
| SigLIP 2, both: combined places | 4 of 5 | 3 of 5 |

All 10 bags, text only, normal photos: SigLIP 2 7 of 10 in both languages, multilingual CLIP 3 of 10 in both.

**Conclusion:** adding the text to the photo helped or changed nothing in the top-5 count. The weights 1, 2 and 3 cannot be told apart on the new bags.
**Limits:** still only 10 bags, described while looking at the photo.

## 2026-12-25: lowercase and gibberish

SigLIP 2, normal photos, the 10 described bags. Repeat with `scripts/test_text_habits.py`.

| Text only, right bag in the top 5 | English | German |
|---|---|---|
| Lowercase (what we do now) | 7 of 10 | 7 of 10 |
| As typed | 7 of 10 | 5 of 10 |
| ALL CAPITALS, not lowercased | 0 of 10 | 0 of 10 |

The English descriptions were already typed in lowercase, so "as typed" is no real test for English.

| Text | Best score |
|---|---|
| 20 full descriptions | 0.137 to 0.203 |
| 12 short but real searches | 0.094 ("blue") to 0.166 |
| 10 gibberish or off-topic texts | 0.050 to 0.129 (highest: "ich will meine tasche zurück") |

**Conclusion:** keep lowercase. No safe limit for gibberish, because "blue" (0.094) scores lower than "???" (0.097).

## 2026-12-25: the finished search page with 500 bags

The real website and model. Photo 1 of every bag was left out of the database (2 stored photos per bag), so places can differ
slightly from the tables above. Searches: the 10 described bags, normal photos.

| Search | Right bag in the top 5 | Slowest search |
|---|---|---|
| English text | 8 of 10 | 0.20 s |
| German text | 7 of 10 | 0.02 s |
| Photo | 10 of 10 | 0.22 s |
| Photo + 2 x English text | 10 of 10 | 0.05 s |

**Limits:** 10 bags, and the photos of each bag share the background of that bag's own video, so real passenger photos will probably do worse.

## 2026-12-25: reality check with real items

Photos by Supreet with a phone: 2 backpacks and 1 cardboard box, each photographed in two different places. One photo of each was
stored among the 500 CO3D bags, the other was the search. Repeat with `scripts/reality_check.py` (needs the private photos).

| Item | Place | Score | Best wrong bag |
|---|---|---|---|
| Black-orange backpack (search photo lying sideways) | 1 | 0.930 | 0.808 |
| Black-brown backpack | 1 | 0.926 | 0.825 |
| Cardboard box | 1 | 0.904 | 0.767 |

The other way round, all three were also in place 1. The website gave the same first places with the original HEIC files; the slowest
search took 0.64 s, slower than before because phone photos are much larger.

**Limits:** only 3 items, and both photos show the same side of the item. German descriptions of them are not tested yet.

## 2026-12-25: show only close matches

The page always showed 5 bags, even bad ones. Now a bag is shown only if its score is close to the best score. SigLIP 2, normal photos.

| Search | Shown if within | Right bag shown before | Right bag shown now | Bags shown on average |
|---|---|---|---|---|
| Photo (1,500 searches) | 0.10 | 95.2% | 95.1% | 4.3 |
| Text (20 searches: 10 bags, 2 languages) | 0.05 | 70% | 70% | 5.0 |
| Photo + 2 x text (same 20) | 0.20 | 100% | 95% | 4.7 |

With only 18 different bags, as in the demo, the three real photos now show 1 bag each instead of 5.

**Limits:** the gaps were chosen on these same searches, and 20 searches are very few. A bag that was never handed in still gets a "possible match":
among 500 bags the best wrong bag typically scores 0.88, higher than some right ones, so a fixed minimum score would not work.
