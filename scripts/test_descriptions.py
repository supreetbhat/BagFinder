"""At which place do we find the right bag from a description, a photo, or both?

Photo 1 of each described bag is the passenger's photo, so it is hidden from the stored ones.
Run: uv run python scripts/test_descriptions.py
"""

import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from bagfinder.embed import embed_text
from bagfinder.search import rank_bags
from run_accuracy import SAVED, photos

BAGS = json.loads((Path(__file__).resolve().parents[1] / "eval/descriptions.json").read_text())["bags"]
clip_text = SentenceTransformer("sentence-transformers/clip-ViT-B-32-multilingual-v1")
TEXT = {"siglip2": embed_text, "clip": lambda t: clip_text.encode(t, normalize_embeddings=True)}


def place(ranked, bag):
    return [name for name, _ in ranked].index(bag) + 1


def by_places(first, second):
    """Combine two rankings by place: being high in both lists wins."""
    points = {}
    for ranked in (first, second):
        for position, (bag, _) in enumerate(ranked, start=1):
            points[bag] = points.get(bag, 0) + 1 / (60 + position)
    return sorted(points.items(), key=lambda item: item[1], reverse=True)


def show(title, rows, bags):
    print(f"\n{title}\n{'':34}" + "".join(f"bag {b['number']:<4}" for b in bags) + "in top 5")
    for name, places in rows.items():
        print(f"{name:34}" + "".join(f"{p:<8}" for p in places) + f"{sum(p <= 5 for p in places)} of {len(places)}")


for kind in ("normal", "white"):
    rows = {}
    for model in ("siglip2", "clip"):
        saved = np.load(SAVED / f"{model}_{kind}.npz")
        vectors, names, paths = saved["vectors"], saved["bags"], photos(kind)
        for item in BAGS:
            bag = item["bag"]
            hidden = next(i for i, p in enumerate(paths) if p.parent.name == bag and p.stem == "1")
            stored = np.arange(len(paths)) != hidden
            table, ids, everything = vectors[stored], names[stored].tolist(), len(set(names.tolist()))
            rank = lambda query: rank_bags(query, table, ids, top=everything)
            photo = vectors[hidden]
            for language in ("english", "german"):
                text = TEXT[model](item[language])
                rows.setdefault(f"{model} text only, {language}", []).append(place(rank(text), bag))
                if model == "siglip2" and language == "english":
                    rows.setdefault("siglip2 photo only", []).append(place(rank(photo), bag))
                    rows.setdefault("siglip2 both: mixed embeddings", []).append(place(rank(photo + text), bag))
                    rows.setdefault("siglip2 both: photo + 2 x text", []).append(place(rank(photo + 2 * text), bag))
                    rows.setdefault("siglip2 both: photo + 3 x text", []).append(place(rank(photo + 3 * text), bag))
                    rows.setdefault("siglip2 both: combined places", []).append(place(by_places(rank(photo), rank(text)), bag))
    # Bags 1-5 gave us the idea for the weights, so only the later bags are a fair test of them.
    for label, part in (("already used", slice(0, 5)), ("new", slice(5, None))):
        show(f"Place of the right bag, stored photos: {kind}, {label}", {k: v[part] for k, v in rows.items()}, BAGS[part])
