"""How much does searching fewer bags help? That is what the lost date does.

For each search, keep the right bag plus a random choice of other bags.
Run: uv run python scripts/test_fewer_bags.py
"""

import numpy as np

from bagfinder.evaluate import hit_rate
from bagfinder.search import rank_bags
from run_accuracy import SAVED

rng = np.random.default_rng(0)
print("bags searched   background removed   normal photos")
rows = {}
for kind in ("white", "normal"):
    saved = np.load(SAVED / f"siglip2_{kind}.npz")
    usable = np.isin(saved["bags"], np.load(SAVED / "siglip2_white.npz")["bags"])
    vectors, bags = saved["vectors"][usable], saved["bags"][usable]
    names = np.unique(bags)
    for size in (488, 200, 100, 50, 20):
        results = []
        for i, bag in enumerate(bags):
            others = rng.choice(names[names != bag], size - 1, replace=False)
            stored = np.isin(bags, np.append(others, bag))
            stored[i] = False
            results.append(rank_bags(vectors[i], vectors[stored], bags[stored].tolist()))
        rows.setdefault(size, []).append(hit_rate(results, bags.tolist()))
for size, (white, normal) in rows.items():
    print(f"{size:13}{white:21.1%}{normal:16.1%}")
