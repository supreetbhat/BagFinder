"""Two questions about typed text, on the 500 CO3D bags with SigLIP 2:
1. Does turning text into lowercase help to find real bags?
2. Do gibberish searches score lower than real descriptions, so that we could block them?

Photo 1 of the described bag is hidden, as in test_descriptions.py.
Run: uv run python scripts/test_text_habits.py
"""

import json
from pathlib import Path

import numpy as np
import torch

from bagfinder.embed import DEVICE, embed_text, load_model
from bagfinder.search import rank_bags
from run_accuracy import SAVED, photos

BAGS = json.loads((Path(__file__).resolve().parents[1] / "eval/descriptions.json").read_text())["bags"]
GIBBERISH = ["asdfgh", "qwertz uiop", "xxxxxxxx", "123456", "???", "blub blub blub", "hallo wie geht es dir",
             "ich will meine tasche zurück", "pizza with extra cheese", "hjkl sdf wer cvb"]

SHORT = ["rucksack", "tasche", "koffer", "bag", "schwarz", "blue", "schwarzer rucksack", "roter koffer", "red handbag",
         "nike", "kleine tasche mit blumen", "hab meinen rucksack im zug vergessen"]


def embed_as_typed(text):
    """Same as embed_text, but without lowercase."""
    model, processor = load_model()
    inputs = processor(text=[text], padding="max_length", max_length=64, truncation=True, return_tensors="pt").to(DEVICE)
    with torch.no_grad():
        vector = model.get_text_features(**inputs).pooler_output[0].cpu().numpy()
    return vector / np.linalg.norm(vector)


# If this copy ever stops matching the real function, the comparison below means nothing.
assert np.allclose(embed_as_typed("ein roter rucksack"), embed_text("ein roter rucksack"), atol=1e-5)

saved = np.load(SAVED / "siglip2_normal.npz")
vectors, names, paths = saved["vectors"], saved["bags"], photos("normal")


def ranking(query, hide=None):
    keep = np.array([not (p.parent.name == hide and p.stem == "1") for p in paths])
    return rank_bags(query, vectors[keep], names[keep].tolist(), top=len(set(names.tolist())))


def places(language, change, embed):
    return [[b for b, _ in ranking(embed(change(i[language])), i["bag"])].index(i["bag"]) + 1 for i in BAGS]


print("1. Place of the right bag, bags 1-10")
for language in ("english", "german"):
    for name, change, embed in (("lowercase (now)", str, embed_text), ("as typed", str, embed_as_typed),
                                ("ALL CAPITALS, no lowercase", str.upper, embed_as_typed)):
        p = places(language, change, embed)
        print(f"{language:8} {name:28}" + "".join(f"{x:<5}" for x in p) + f"top 5: {sum(x <= 5 for x in p)} of {len(p)}")

print("\n2. Best score and lead of place 1 over place 6")


def best_and_lead(text, hide=None):
    r = ranking(embed_text(text), hide)
    return r[0][1], r[0][1] - r[5][1]


for title, texts in (("real", [(i[l], i["bag"]) for l in ("english", "german") for i in BAGS]),
                     ("short", [(s, None) for s in SHORT]),
                     ("gibberish", [(g, None) for g in GIBBERISH])):
    for text, hide in texts:
        best, lead = best_and_lead(text, hide)
        print(f"{title:10}{best:.3f}  {lead:.3f}  {text[:60]}")
