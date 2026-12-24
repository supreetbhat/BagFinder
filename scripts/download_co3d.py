"""Download 500 real bags (3 photos and 3 masks each) for the accuracy test.

Source:  CO3Dv2 by Meta, https://github.com/facebookresearch/co3d
Licence: CC BY-NC 4.0, non-commercial only. Do not publish the photos.

The full archives are 408 GB. A zip file has a list of contents at its end, so we
read that list and then fetch only the files we want. Running this again skips
files that are already there.

Run: uv run python scripts/download_co3d.py
"""

import json
import random
import re
import struct
import time
import urllib.request
import zipfile
import zlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from io import BufferedReader, RawIOBase
from pathlib import Path

LINKS = "https://raw.githubusercontent.com/facebookresearch/co3d/main/co3d/links.json"
TARGET = Path(__file__).resolve().parents[1] / "data/co3d"
BAGS = {"backpack": 250, "handbag": 125, "suitcase": 125}
ANGLES = (0.0, 0.33, 0.66)  # start, one third and two thirds of the walk around the bag


def fetch(url, start=None, end=None, tries=4):
    headers = {} if start is None else {"Range": f"bytes={start}-{end}"}
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40) as reply:
                return reply.read()
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(2**attempt)


class RemoteFile(RawIOBase):
    """Lets zipfile read a file on the internet without downloading all of it."""

    def __init__(self, url):
        self.url, self.position = url, 0
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=40) as reply:
            self.size = int(reply.headers["Content-Length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = offset + (0, self.position, self.size)[whence]
        return self.position

    def readinto(self, buffer):
        end = min(self.position + len(buffer), self.size)
        if end <= self.position:
            return 0
        data = fetch(self.url, self.position, end - 1)
        buffer[: len(data)] = data
        self.position += len(data)
        return len(data)


def list_bags(url):
    """Return {bag: {photo name: (photo entry, mask entry)}} for one archive."""
    photos, masks = defaultdict(dict), defaultdict(dict)
    for entry in zipfile.ZipFile(BufferedReader(RemoteFile(url), 1 << 20)).infolist():
        match = re.fullmatch(r"[^/]+/([^/]+)/(images|masks)/([^/]+)\.(jpg|png)", entry.filename)
        if match:
            bag, kind, name, _ = match.groups()
            (photos if kind == "images" else masks)[bag][name] = entry
    return {bag: {n: (e, masks[bag][n]) for n, e in found.items() if n in masks[bag]} for bag, found in photos.items()}


def read_entry(url, entry):
    """Fetch one file out of the archive with a single request."""
    data = fetch(url, entry.header_offset, entry.header_offset + 30 + 1024 + entry.compress_size)
    name_length, extra_length = struct.unpack("<HH", data[26:30])
    begin = 30 + name_length + extra_length
    body = data[begin : begin + entry.compress_size]
    if entry.compress_type == zipfile.ZIP_DEFLATED:
        body = zlib.decompress(body, -15)
    if zlib.crc32(body) != entry.CRC:
        raise OSError(f"{entry.filename} arrived damaged")
    return body


def save(job):
    url, entry, path = job
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_bytes(read_entry(url, entry))
    part.rename(path)


def choose(category, links, wanted):
    """Pick the bags for one category, always the same ones."""
    links = links[category]
    urls = links if isinstance(links, list) else list(links.values())
    candidates = []
    for url in urls:
        for bag, found in sorted(list_bags(url).items()):
            if len(found) >= 50:
                candidates.append((url, bag, found))
        if len(candidates) >= wanted:
            break
    jobs = []
    for url, bag, found in random.Random(0).sample(candidates, wanted):
        names = sorted(found)
        for number, angle in enumerate(ANGLES, start=1):
            photo, mask = found[names[int(angle * (len(names) - 1))]]
            folder = TARGET / f"{category}_{bag}"
            jobs += [(url, photo, folder / f"{number}.jpg"), (url, mask, folder / f"{number}_mask.png")]
    return jobs


def main():
    links = json.loads(fetch(LINKS))["full"]
    with ThreadPoolExecutor(3) as pool:
        jobs = [job for part in pool.map(lambda c: choose(c, links, BAGS[c]), BAGS) for job in part]
    print(f"{len(jobs)} files to check or download", flush=True)
    with ThreadPoolExecutor(16) as pool:
        for done, _ in enumerate(pool.map(save, jobs), start=1):
            if done % 500 == 0:
                print(f"{done} of {len(jobs)}", flush=True)
    print("Done:", TARGET)


if __name__ == "__main__":
    main()
