"""Show why searches fail. Run: uv run python scripts/show_failures.py

Makes data/failures.jpg. Each row: the search photo, the two stored photos of the
right bag (green), and the bag the app put first instead (red).
"""

import random
import time

import numpy as np
from PIL import Image, ImageOps

from bagfinder.search import rank_bags
from run_accuracy import DATA, FOLDERS, SAVED, photos, search_all

saved = np.load(SAVED / "siglip2_white.npz")
vectors, bags = saved["vectors"], saved["bags"].tolist()
paths = photos("white")
results = search_all(vectors, saved["bags"])
found = np.array([bag in [b for b, _ in r] for r, bag in zip(results, bags, strict=True)])
print(f"found {found.sum()} of {len(found)}, failed {(~found).sum()}")

share = np.array([(np.asarray(Image.open(FOLDERS["normal"] / p.parent.name / f"{p.stem}_mask.png").convert("L")) > 127).mean() for p in paths])
for low, high in ((0, 0.05), (0.05, 0.15), (0.15, 0.3), (0.3, 1.01)):
    group = (share >= low) & (share < high)
    if group.any():
        print(f"bag fills {low:.0%}-{min(high, 1):.0%} of the photo: {group.sum()} searches, found {found[group].mean():.1%}")
for angle in "123":
    group = np.array([p.stem == angle for p in paths])
    print(f"search with photo {angle}: found {found[group].mean():.1%}")

start = time.perf_counter()
for i in range(200):
    rank_bags(vectors[i], vectors, bags)
print(f"ranking takes {(time.perf_counter() - start) / 200 * 1000:.2f} ms")

SIZE, rows = 200, random.Random(1).sample(list(np.flatnonzero(~found)), 7)
sheet = Image.new("RGB", (SIZE * 4 + 30, SIZE * len(rows)), "gray")
for y, i in enumerate(rows):
    right = [j for j in range(len(bags)) if bags[j] == bags[i] and j != i]
    wrong = max((j for j in range(len(bags)) if bags[j] == results[i][0][0]), key=lambda j: vectors[j] @ vectors[i])
    for x, (j, colour) in enumerate(((i, "blue"), (right[0], "green"), (right[1], "green"), (wrong, "red"))):
        tile = ImageOps.pad(Image.open(paths[j]), (SIZE - 12, SIZE - 12), color="white")
        sheet.paste(ImageOps.expand(tile, 5, colour), (x * SIZE + (0, 15, 15, 30)[x], y * SIZE))
sheet.save(DATA / "failures.jpg", quality=90)
