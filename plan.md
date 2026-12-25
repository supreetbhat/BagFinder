# Plan: BagFinder version 1

Each step ends with a check that passes or fails. We do not start a step until the one before it passes.

| # | Step | Who | Check |
|---|---|---|---|
| 1 (done 2026-12-24) | Turn a photo into an embedding | Supreet | `./check` passes |
| 2 (done 2026-12-24) | Turn text into an embedding | Supreet | A German sentence scores higher with the right photo |
| 3 (done 2026-12-24) | Score and rank bags (best photo wins, no duplicates) | Supreet | Tests for the max rule and for duplicates pass |
| 4a (photos done 2026-12-25, German descriptions open) | Reality check: about 3 real bags (own or friends'), 3 photos each in different places, with a German description | Supreet | Every folder in `data/my_bags/` has 3 photos and `description.txt` |
| 4b (done 2026-12-24) | Download 500 CO3D bags, 3 photos and masks each (`scripts/download_co3d.py`) | Claude | All 1,500 photos load, source and licence are written down |
| 5 (done 2026-12-25) | Accuracy test: recall@5 for photo and text | Supreet | One command prints the numbers for both models |
| 6 (done 2026-12-25: SigLIP 2) | Pick the model using the rule in `decisions.md` | Supreet | Winner and numbers written in `decisions.md` |
| 7a (done 2026-12-25) | Database and its rules: clerks, add a bag, mark returned, find bags since the lost date | Supreet (design) | Login, domain, returned-bag and lost-date tests pass |
| 7b (done 2026-12-25, tried by Supreet) | Clerk web pages: log in, add a bag, mark returned | Claude | Adding a bag without logging in is refused; a clerk can add a bag in the browser |
| 8 (done 2026-12-25, tried by Supreet) | Search page | Claude | A search in the browser shows 5 bags with stations |
| 9 (done 2026-12-25) | Automated checks on GitHub, README | Both | Checks are green, a stranger can run it |
| 10 (done 2026-12-25, tried by Supreet) | Demo mode: both sides, private copy per visitor, limits | Claude | The five demo checks in `spec.md` pass, Supreet has tried it |
| 11 (done 2026-12-25, tried by Supreet on a phone) | Put the demo on Google Cloud Run | Both | A stranger can use it from a phone; cost limits are set |

**Order change (2026-12-24):** step 5 starts with the CO3D photos before 4a is finished, because friends' photos take time to arrive. The reality check is added when they do, and before step 6 if possible.

**Update (2026-12-25):** the model (step 6) was chosen without 4a, because the friends' photos are not here yet. 4a is still open: when the photos arrive, we run them through SigLIP 2 and check the choice again.

**Reality check (2026-12-25):** Supreet took 2 photos each of 2 backpacks and a cardboard box, sorted into `clerk_uploads` and `passenger_uploads`. That is fewer photos than planned, but it tests what matters: two different places.

**Split (2026-12-25):** step 7 became 7a and 7b, so each part is small enough to review.

**Riskiest step: 5.** If accuracy is below 80%, we look at the failed searches before changing anything.
