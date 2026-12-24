"""Check that all 500 CO3D bags are complete. Run: uv run python scripts/verify_co3d.py

A few masks from CO3D are empty. Those photos are fine for the normal test, but their
background cannot be removed, so the bags are listed in data/co3d/no_mask.txt.
"""

import hashlib
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

FOLDER = Path(__file__).resolve().parents[1] / "data/co3d"
FILES = {f"{n}{end}" for n in (1, 2, 3) for end in (".jpg", "_mask.png")}


def check(bag):
    if {f.name for f in bag.iterdir()} != FILES:
        return [f"{bag.name}: wrong files"], [], [], False
    problems, hashes, shares, empty_mask = [], [], [], False
    for n in (1, 2, 3):
        photo = Image.open(bag / f"{n}.jpg").convert("RGB")
        mask = Image.open(bag / f"{n}_mask.png").convert("L")
        if photo.size != mask.size:
            problems.append(f"{bag.name}/{n}: photo {photo.size} and mask {mask.size} differ")
        share = float((np.asarray(mask) > 127).mean())
        shares.append(share)
        if share < 0.02:
            empty_mask = True
        hashes.append(hashlib.sha256(photo.tobytes()).hexdigest())
    return problems, hashes, shares, empty_mask


bags = sorted(p for p in FOLDER.iterdir() if p.is_dir())
with ThreadPoolExecutor(8) as pool:
    results = list(pool.map(check, bags))
problems = [p for r in results for p in r[0]]
hashes = [h for r in results for h in r[1]]
shares = [s for r in results for s in r[2]]
print("bags:", len(bags), dict(Counter(b.name.split("_")[0] for b in bags)))
print("photos opened:", len(hashes), "| exact copies:", len(hashes) - len(set(hashes)))
print(f"bag fills {np.median(shares):.0%} of a typical photo")
no_mask = [bag.name for bag, r in zip(bags, results, strict=True) if r[3]]
(FOLDER / "no_mask.txt").write_text("\n".join(no_mask) + "\n")
print("bags with an empty mask:", len(no_mask), "(left out of the background test)")
print("problems:", len(problems), *problems[:15], sep="\n  ")
sys.exit(1 if problems or len(bags) != 500 else 0)
