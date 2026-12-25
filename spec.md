# Spec: BagFinder version 1

Status: APPROVED by Supreet on 2026-12-24. Based on `intent.md` and `decisions.md`.

## What it does
A clerk at any station adds a found bag. A passenger searches all stations at once by photo, text or both, and sees up to 5 possible matches with their station.

## Clerk adds a bag
1. Logs in with email and password. The email must end with the organisation's domain (demo: `@bagfinder.example`); any other email is refused.
2. Uploads 1 to 5 photos of the OUTSIDE of the bag. The page warns: do not photograph the contents. A name tag on the outside may be visible.
3. The station is filled in from the clerk's account.
4. The app saves the photos, turns each into an embedding, and saves those too.
5. The bag is searchable straight away.
6. The clerk can mark a bag as returned. It then disappears from search.

## Passenger searches
1. Opens the site. No login.
2. Gives a photo, a description (German or English), or both, and the date the bag was lost. The date is required.
3. Sees the top 5 bags: photo, station, date found.
4. The page says "possible match" and "bring proof that it is yours". It never says "this is your bag".

## Rules
- Only bags found from 1 day before the lost date onwards are searched. The extra day forgives a small mistake.
- A bag's score is its best photo score (the maximum).
- Only bags that score close to the best one are shown, so a clear match is not followed by unrelated bags. Never more than 5.
- Each bag appears once in the results, however many photos it has.
- The system never asks for, stores or shows bag contents.
- The search photo is not saved.
- Only logged-in clerks can add bags or mark them returned.

## How we know it works
Checked on 2026-12-25. The numbers are in `results.md`; every other point has a test in `tests/`.

- [x] Photo search: right bag in the top 5 for at least 80% of searches, among 500+ bags. Result: 95.2% with normal photos (500 bags). With the background removed it is 75.8% (488 bags), below the target.
- [x] Text search: measured with the same test and reported separately. Result: 7 of 10 in English and 7 of 10 in German, so not yet at 80%, and 10 bags are too few to be sure.
- [x] A search takes under 2 seconds on the MacBook, after the model has loaded. Result: the slowest of 40 searches took 0.22 seconds, with 500 bags. Large phone photos took up to 0.64 seconds.
- [x] Adding a bag without logging in is refused.
- [x] Logging in with an email outside the organisation's domain is refused.
- [x] No duplicates: if a bag has 3 stored photos and all 3 match the search, the results show that bag once, not 3 times.
- [x] A returned bag does not appear.
- [x] Lost on the 10th: a bag found on the 9th or later can appear, a bag found on the 8th does not.
- [x] Searching without a lost date is refused with a clear message.
- [x] Searching with no photo and no text (or only spaces) shows "Please describe your bag" and does not search.
- [x] Uploading a file that is not a photo shows a clear message, and no bag is saved.

The search photo must never be one of the photos already stored, or the test is cheating.

Two results, always reported separately:
- **Main test:** 500 CO3D bags. Every bag has its own video: its photos share a background, and other bags usually have a different one. So the background can give the answer away. We test with normal photos and with the background removed.
- **Reality check:** about 3 real bags photographed in different places. Too few for a percentage, so we report counts. Result: 3 of 3 in first place (2 backpacks and a cardboard box).

## Tools
Python, FastAPI (website and API), SQLite (bags and clerks), NumPy (search), SigLIP 2 base as the embedding model (chosen by our test), pytest (tests).

## Who writes what
- **Supreet:** architecture and database design, embedding, search, scoring, accuracy test.
- **Claude:** project setup, login, web pages, automated checks.

## Not in version 1
Passenger login, company single sign-on, FAISS, LLM, fancy UI. Match alerts only if time allows.

## Public demo
- Demo mode is a switch that is off by default. The normal app and its login stay as they are.
- The start page has two buttons: "I lost a bag" and "I'm a clerk at Köln Hbf". No password; the normal login is switched off in the demo.
- Every visitor gets a private copy with about 20 starting bags at several stations. Nobody sees what another visitor uploads.
- A private copy ends after 1 hour. After that its bags and photos can no longer be opened. They are deleted at the next visit by anyone, or when the server stops. A server restart also ends all copies.
- Limits per visitor: 10 added bags, 3 photos per bag. At most 50 visitors at once; the next one sees "The demo is busy". A place becomes free early if its visitor did nothing for 15 minutes, or after 1 minute if it was never used. All uploads together: at most 500 MB.
- Every page says: this is a demo, do not upload people, bag contents or personal details.
- Starting bags: Supreet's own items and photos with a free licence, credited in the README. No CO3D photos.

How we know it works:
- [x] A visitor adds a bag as a clerk and finds it as a passenger.
- [x] A second visitor cannot see that bag, or open its photo.
- [x] After 1 hour the bag and its photo are gone.
- [x] Each limit shows a clear message and saves nothing.
- [x] With demo mode off, nobody gets in without a password.

## Decided during the build
Suggested by Claude and built in. Supreet tried the site and asked to close these points on 2026-12-25.
- **Photo and text together:** photo + 2 x text. Photo scores vary about twice as much between bags as text scores, so this gives both about equal say.
- **Lost date in the future:** refused with a clear message, because it is probably a typing mistake.
- **Lowercase:** kept. German text finds 7 of 10 bags with it and 5 of 10 without it.
- **Gibberish text:** not blocked. There is no safe limit: "blue" scores lower than "???".

## Still open
- German descriptions for the real items (step 4a in `plan.md`).
