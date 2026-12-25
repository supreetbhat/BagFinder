# BagFinder

[![check](https://github.com/supreetbhat/BagFinder/actions/workflows/check.yml/badge.svg)](https://github.com/supreetbhat/BagFinder/actions/workflows/check.yml)

Find a lost bag across all train stations with a photo, a description in German or English, or both.

**[Try the live demo](https://bagfinder-651112973478.europe-west1.run.app/demo)**: add a bag as a clerk, then find it as a passenger. No sign-up. The first visit can take about 30 seconds while the server starts.

[<img src="docs/video.jpg" alt="Play the 30-second video" width="560">](docs/video.mp4)

*Click to play the video (30 seconds, made with AI to show the idea). The real app looks like this:*

<img src="docs/search.png" alt="A German search for a black backpack with orange zips finds the right bag first" width="560">

## The problem

You get off the train and notice too late that your bag is still on it. Someone hands it in, but at another station, and you have no idea which one. Today you ask at the office near you, and they can only write down your complaint. Even with one central office, someone would have to look through hundreds or thousands of bags.

With BagFinder, a clerk at any station adds photos of a found bag. You search all stations at once and see up to five possible matches, each with its station and the date it was found.

## How it works

1. A clerk logs in and uploads 1 to 5 photos of the outside of the bag.
2. An AI model (SigLIP 2) turns each photo into an embedding: 768 numbers that describe what is in the picture.
3. The passenger's photo or text becomes 768 numbers too. Bags with the most similar numbers come first.
4. The page only says "possible match". The clerk still checks that the bag really is yours.

## Results

How often the right bag is in the top 5. The search photo is never one of the stored photos.

| Search | SigLIP 2 (chosen) | Multilingual CLIP |
|---|---|---|
| Photo (488 bags, 1,464 searches) | **95.2%** | 82.4% |
| Photo, background removed (same bags) | **75.8%** | 58.9% |
| My own photos, two different places (3 items among 500 bags) | **3 of 3** | not tested |
| English text (10 bags, normal photos) | **7 of 10** | 3 of 10 |
| German text (10 bags, normal photos) | **7 of 10** | 3 of 10 |

Among 500 bags, the slowest search took 0.22 seconds with small test photos and 0.64 seconds with large phone photos, on an M4 Pro. All measurements are in [results.md](results.md).

**Did it reach my target?** I wanted the right bag in the top 5 for at least 80% of searches. Photo search does, with 95.2% (95.1% in the app, which hides weak matches). It falls to 75.8% when the background is removed, and text alone finds 7 of 10, so those two are not there yet.

**How far to trust these numbers**
- Every test bag has its own video. The 3 photos of one bag share the same background, while other bags usually have a different one. So the model can recognise the place and not only the bag. That is why I also tested without the background. Real passenger photos will probably do worse than 95.2%.
- Ten descriptions are few. They were written while looking at the photo, and the German ones are AI translations.
- The test with my own photos is the most realistic one, but it has only 3 items (2 backpacks and a cardboard box), and both photos show the same side.

## Decisions I would defend

- **The lost date is required.** A bag handed in before you lost yours cannot be yours. Fewer bags to compare means fewer wrong matches: with the background removed, the right bag is in the top 5 for 75.8% of searches among 488 bags, and 91.1% among 50.
- **The best photo wins, not the average.** You may only have a photo of the front. A bag should not lose points because the clerk also photographed the back.
- **No vector database.** Comparing 1,500 photos takes 0.02 ms with NumPy, so FAISS would add work without a benefit.
- **The model was chosen by a test**, with the rule written down before I saw any results.

The full list, with reasons, is in [decisions.md](decisions.md).

## Run it

You need [uv](https://docs.astral.sh/uv/) and Python 3.12. The model is downloaded the first time.

```bash
uv sync
uv run python scripts/add_clerk.py katharina@bagfinder.example "Köln Hbf"   # asks for a password
uv run uvicorn bagfinder.web:app
```

- Passenger search: http://localhost:8000
- Clerk pages: http://localhost:8000/clerk
- Tests: `./check`
- The demo on your own computer: `BAGFINDER_DEMO=1 uv run uvicorn bagfinder.web:app`, then open http://localhost:8000/demo

The live demo runs on Google Cloud Run. Every visitor gets a private copy that ends after an hour, so nobody sees what others upload.

## How I used AI

I followed Anthropic's [AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook) with Claude Code. Each stage leaves a file you can read:

| Stage | In this repo |
|---|---|
| Plan | [intent.md](intent.md): the problem, in my own words |
| Design | [spec.md](spec.md) and [decisions.md](decisions.md): approved before any code was written |
| Build | [plan.md](plan.md): small steps, each with a check |
| Test | `./check`, plus the accuracy test in [results.md](results.md) |

I used AI to speed up the work, guided by my own knowledge of the problem. I designed the architecture and the database, set the requirements, made the decisions and wrote the search core. For testing, I set the accuracy target, chose the test data, wrote the English bag descriptions and raised cases such as a missing photo, an empty search, gibberish text and the lost date.

## Known limits

This is a portfolio project. The live demo has no passwords and limits what each visitor can upload. Before real stations could use the app, it would need:
- a limit on login attempts, and on the total size of all uploads
- storage that survives a server restart
- a check of the privacy rules (GDPR), because a name tag may be visible in a photo
- a way to check who a bag belongs to that does not rely on the name tag alone

## Credits

Demo photos: my own, and photos in the public domain. Each one is listed with its photographer and source in [demo/bags.json](demo/bags.json).

Test photos: [CO3Dv2](https://github.com/facebookresearch/co3d) by Meta, CC BY-NC 4.0. They were used only for testing and are not part of this repo. Model: [SigLIP 2](https://huggingface.co/google/siglip2-base-patch16-224) by Google, Apache 2.0.
