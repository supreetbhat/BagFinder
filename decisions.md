# Decisions

## 1. How a found bag is scored
**Decision:** a bag's score is its single best photo score (the maximum), not the average.

**Why (my words):** She uploaded only the front picture, and it scores highest with bag A's front side.

**Example:** A = 0.91, 0.40, 0.35 -> 0.91. B = 0.60, 0.60, 0.60 -> 0.60. A ranks first. With the average, B would wrongly win (0.60 vs 0.55).

## 2. Clerk login
**Decision:** clerks log in with their organisation email. The email must end with the organisation's domain. Passengers have no login. This replaces point 2 in section 5 of `intent.md`.

**How in version 1:** we create the clerk accounts ourselves (email + hashed password, linked to one station). No public sign-up, so strangers cannot add fake bags. Real company single sign-on comes later.

## 3. No FAISS in version 1
**Decision:** compare against every photo with NumPy.

**Why:** measured on my Mac: 0.02 ms for 1,500 photos, 26 ms for 1,000,000. Revisit if we have far more photos, many searches at once, or too little memory.

## 4. Model
**Decision:** our own test picks the model. German is a must-have.

**Finalists:** SigLIP 2 base, and multilingual CLIP (clip-ViT-B-32-multilingual-v1).

**Ruled out:** original CLIP (mainly English), DINOv2 (cannot read text), jina-clip-v2 (non-commercial licence).

**Rule, set before testing:** pick the model that finds the right bag most often, if a search takes under 2 seconds. If they are nearly equal, pick the smaller one.

**Winner:** SigLIP 2 base (Supreet, 2026-12-25).

**Why (my words):** it's finding more bags, in other words its score is better.

**Against the rule:** it finds the right bag more often in every test. German, my must-have, works better too (7 of 10 against 3 of 10). The slowest of 40 searches took 0.22 seconds, far below 2 seconds. The two were not nearly equal, so size did not decide it.

**Numbers, right bag in the top 5 (SigLIP 2 / multilingual CLIP):** normal photos 95.2% / 82.4% (488 bags); background removed 75.8% / 58.9% (488 bags); English text 7 / 3 of 10; German text 7 / 3 of 10.

**Known limits:** only 10 descriptions, the German was translated by Claude, and no photos from two different places yet.

**LLM:** not in version 1. Add one to re-check the top matches only if our accuracy test misses the 80% target. (Confirmed by Supreet, 2026-12-24.)

## 5. Name tags in photos
**Decision:** a name tag on the outside of the bag may be visible in photos.

**Why:** it is displayed on the outside of the bag, so it is already public.

**Known risk:** at a station only people nearby can read it; on the website anyone can. A thief could use the name to claim the bag, so clerks must not accept the name alone as proof. Check the privacy rules (GDPR) before any real use. Demo photos show no real person's details.

## 6. Feedback loop
**Decision:** follow Anthropic's guideline. After a code change, Claude looks for edge cases, runs `./check`, fixes its own mistakes and only then answers. A hook on my laptop, not in this repo, sends Claude back if it skips the run. This replaces the earlier rule that only Supreet runs tests.

**Protection (suggested by Claude, closed on 2026-12-25 when Supreet asked to finish the open points):** Claude must ask before changing an existing test, and cannot write test results by hand.

## 7. Empty search
**Decision:** if a passenger gives no photo and no text, stop and show "Please describe your bag".

**Why:** measured: empty text scores almost the same for every picture (0.089, 0.092, 0.093), so the results would be close to random.

## 8. Search from the lost date
**Decision:** the passenger gives the date the bag was lost, and we search only bags found from 1 day before that date on. The date is required; we never search everything.

**Why:** a bag handed in before that date cannot be theirs, so there are fewer wrong matches and less to search. The extra day forgives a small mistake.

## 9. Test photos
**Decision:** 500 bags from CO3D (Meta), plus about 3 bags from friends as a reality check.

**Why:** the photos must look like real life, and we must know which photos show the same bag. Amazon's photos are too clean. The Kaggle sets do not say which photos show the same bag.

**Licence:** CO3D is non-commercial. The photos are only used for testing, stay out of GitHub and are credited in the README.

## 10. Database rules
I designed the architecture and the database: clerks tied to a station, bags, photos with their embeddings, and the lost date rule.

- **Returning a bag:** only a clerk at the bag's own station can mark it returned.
- **Photos:** each photo is saved again as a JPEG. This removes hidden data such as the GPS position, and every browser can open it.
- **Wrong login:** always the same message, "Wrong email or password", so strangers cannot find out who has an account.

## 11. Where the demo runs
**Decision:** Google Cloud Run, inside its free monthly limits (Supreet, 2026-12-25).

**Why:** the app needs up to 2.3 GB of memory (measured). Render's free plan has 512 MB, and Hugging Face asks for a paid plan. Cloud Run costs nothing while nobody uses it, up to a monthly limit.

**Known risks:** it needs a card, and use above the free limit costs money. So we allow only one server, and Supreet set a budget alert of 5 a month. The alert only sends an email.

**Settings:** region `europe-west1`, 2 CPUs, 4 GB, at most 1 server, off when idle, own account without rights.

**Take it offline:** `gcloud run services delete bagfinder --region europe-west1`

## 12. Only close matches
**Decision:** show only bags that score close to the best one, at most 5 (Supreet, 2026-12-25).

**Why (my words):** there are only a few bags in the cloud and we select the top 5, so it was showing 5 bags for every search.

**Price:** in our tests, 1 of 20 searches with photo and text lost the right bag. Photo search fell from 95.2% to 95.1%.
