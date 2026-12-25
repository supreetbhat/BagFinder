"""Real items photographed in two different places, hidden among the 500 CO3D bags.

The clerk's photo is stored, the passenger's photo is the search. Then the other way round.
Run: uv run python scripts/reality_check.py
"""

from pathlib import Path

import numpy as np

from bagfinder.embed import embed_image
from bagfinder.search import rank_bags
from run_accuracy import SAVED

FOLDER = Path(__file__).resolve().parents[1] / "data/my_bags"
ITEMS = {  # name: (clerk's photo, passenger's photo)
    "black-orange backpack": ("IMG_4525.HEIC", "IMG_4529.HEIC"),
    "black-brown backpack": ("IMG_4526.HEIC", "IMG_4527.HEIC"),
    "cardboard box": ("IMG_4530.HEIC", "IMG_4531.HEIC"),
}

saved = np.load(SAVED / "siglip2_normal.npz")
clerk = {name: embed_image(FOLDER / "clerk_uploads" / files[0]) for name, files in ITEMS.items()}
passenger = {name: embed_image(FOLDER / "passenger_uploads" / files[1]) for name, files in ITEMS.items()}

for title, stored, searches in (("search with the passenger's photo", clerk, passenger),
                                ("other way round", passenger, clerk)):
    vectors = np.vstack([saved["vectors"], *stored.values()])
    names = saved["bags"].tolist() + list(stored)
    print(f"\n{title}, {len(set(names))} items stored")
    for name, search in searches.items():
        ranked = rank_bags(search, vectors, names, top=len(set(names)))
        place = [bag for bag, _ in ranked].index(name) + 1
        other = next(item for item in ranked if item[0] != name)
        print(f"{name:24} place {place:<4} score {dict(ranked)[name]:.3f}   best other: {other[1]:.3f} {other[0]}")
