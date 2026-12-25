# BagFinder

Learning project. Supreet owns it and must be able to explain every decision. Claude guides.

## Who does what
- Supreet decides requirements, models and trade-offs. Claude suggests and labels it a suggestion. Nothing is recorded as decided until Supreet says so.
- Supreet writes `embed.py`, `search.py` and `evaluate.py` in `src/bagfinder/`. Claude gives hints first, and full code only if asked.
- Supreet designs the architecture and the database.
- Claude writes setup, login and web pages. Supreet reviews them.

## How we work
- One small task at a time, in plain English. Keep replies short. Everything Supreet needs is in the chat, never only in a file like `coach.md`.
- Follow `plan.md` in order. A step is done when `./check` passes and Supreet can explain the code.
- If the build has to differ from `spec.md` or `plan.md`, update the file and say why.
- Feedback loop, before answering Supreet about a code change: look for edge cases, write tests for them, run `./check`, fix, repeat until it passes. Then say what was found.
- If a test fails, fix the code, not the test.
- Never report a test, number or model result that was not run.

## Commands
- Tests: `./check` (healthy: `RESULT: PASSED`)
- Read the last result: `./check --status`
- Add a package: `uv add <name>`

## Edge-case checklist
Go through this for every function, and test the ones that can really happen:
- Missing: no file, no text, empty list, nothing in the database
- Wrong kind: not a photo, broken file, wrong type
- Extreme: tiny, huge, very long text
- Unusual but valid: phone photo turned sideways, iPhone HEIC, black-and-white, transparent PNG, German umlauts
- Twice: same bag, same photo or same click repeated
- Not allowed: not logged in, wrong station, already returned
