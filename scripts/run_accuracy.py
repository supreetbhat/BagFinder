"""Accuracy test on the 500 CO3D bags.

Every photo plays the passenger's search once. That photo is hidden from the
stored ones, so the test cannot cheat. We count how often the right bag is found.

uv run python scripts/run_accuracy.py white          make copies with a white background
uv run python scripts/run_accuracy.py close          make close-up copies
uv run python scripts/run_accuracy.py embed siglip2 normal   save embeddings (model, kind of photo)
uv run python scripts/run_accuracy.py report         print the results
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from bagfinder.evaluate import hit_rate
from bagfinder.search import rank_bags

DATA = Path(__file__).resolve().parents[1] / "data"
FOLDERS = {
    "normal": DATA / "co3d",
    "white": DATA / "co3d_white",  # background removed
    "close": DATA / "co3d_close",  # cut closely around the bag, background kept
    "close_white": DATA / "co3d_close_white",  # both
}
SAVED = DATA / "embeddings"
MODELS = ("siglip2", "clip")


def photos(kind):
    return sorted(p for p in FOLDERS[kind].glob("*/?.jpg"))


def make_white():
    no_mask = set((FOLDERS["normal"] / "no_mask.txt").read_text().split())

    def whiten(path):
        photo = Image.open(path).convert("RGB")
        mask = Image.open(path.with_name(f"{path.stem}_mask.png")).convert("L").point(lambda v: 255 if v > 127 else 0)
        target = FOLDERS["white"] / path.parent.name / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        Image.composite(photo, Image.new("RGB", photo.size, "white"), mask).save(target, quality=95)

    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(whiten, [p for p in photos("normal") if p.parent.name not in no_mask]))
    print(len(made), "photos with a white background")


def make_close():
    """Cut a square around the bag with a 5% margin, so the bag fills the picture."""
    usable = photos("white")

    def cut(path):
        folder = FOLDERS["normal"] / path.parent.name
        mask = Image.open(folder / f"{path.stem}_mask.png").convert("L").point(lambda v: 255 if v > 127 else 0)
        left, top, right, bottom = mask.getbbox()
        half = max(right - left, bottom - top) * 1.1 / 2
        x, y = (left + right) / 2, (top + bottom) / 2
        square = tuple(round(v) for v in (x - half, y - half, x + half, y + half))
        width, height = mask.size
        inside = (max(square[0], 0), max(square[1], 0), min(square[2], width), min(square[3], height))
        for kind, source in (("close", folder / path.name), ("close_white", path)):
            photo = Image.open(source).convert("RGB")
            if kind == "close":
                result = photo.crop(inside)  # a real photo has nothing beyond its edge
            else:
                result = Image.new("RGB", (square[2] - square[0], square[3] - square[1]), "white")
                result.paste(photo.crop(inside), (inside[0] - square[0], inside[1] - square[1]))
            target = FOLDERS[kind] / path.parent.name / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            result.save(target, quality=95)

    with ThreadPoolExecutor(8) as pool:
        print(len(list(pool.map(cut, usable))), "close-up photos of each kind")


def embed(model, kinds):
    SAVED.mkdir(exist_ok=True)
    for kind in kinds:
        paths = photos(kind)
        start = time.perf_counter()
        if model == "siglip2":
            from bagfinder.embed import embed_image

            vectors = np.stack([embed_image(p) for p in paths])
        else:
            from sentence_transformers import SentenceTransformer

            from bagfinder.embed import load_image

            vectors = SentenceTransformer("clip-ViT-B-32").encode(
                [load_image(p) for p in paths], normalize_embeddings=True, batch_size=32)
        np.savez(SAVED / f"{model}_{kind}.npz", vectors=vectors, bags=[p.parent.name for p in paths])
        print(f"{model} {kind}: {len(paths)} photos, {(time.perf_counter() - start) / len(paths) * 1000:.0f} ms each", flush=True)


def search_all(vectors, bags):
    """Search once with every photo, always hiding that photo from the stored ones."""
    results = []
    for i in range(len(bags)):
        stored = np.arange(len(bags)) != i
        results.append(rank_bags(vectors[i], vectors[stored], bags[stored].tolist()))
    return results


def report():
    print(f"{'model':9}{'photos':13}{'bags':>6}{'searches':>10}{'top 1':>8}{'top 5':>8}   top 5 by type")
    for model in MODELS:
        usable = set(np.load(SAVED / f"{model}_white.npz")["bags"].tolist())
        for kind in FOLDERS:
            if not (SAVED / f"{model}_{kind}.npz").exists():
                continue
            saved = np.load(SAVED / f"{model}_{kind}.npz")
            keep = np.array([b in usable for b in saved["bags"]])  # the same bags in every row
            vectors, bags = saved["vectors"][keep], saved["bags"][keep]
            results, answers = search_all(vectors, bags), bags.tolist()
            top1 = hit_rate([r[:1] for r in results], answers)
            top5 = hit_rate(results, answers)
            types = []
            for name in ("backpack", "handbag", "suitcase"):
                own = [(r, a) for r, a in zip(results, answers, strict=True) if a.startswith(name)]
                types.append(f"{name} {hit_rate([r for r, _ in own], [a for _, a in own]):.1%}")
            print(f"{model:9}{kind:13}{len(set(answers)):>6}{len(answers):>10}{top1:>8.1%}{top5:>8.1%}   {', '.join(types)}")


if __name__ == "__main__":
    command = sys.argv[1:]
    if command == ["white"]:
        make_white()
    elif command == ["close"]:
        make_close()
    elif len(command) >= 3 and command[0] == "embed" and command[1] in MODELS and set(command[2:]) <= set(FOLDERS):
        embed(command[1], command[2:])
    elif command == ["report"]:
        report()
    else:
        sys.exit(__doc__)
