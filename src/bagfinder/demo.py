"""Public demo: every visitor plays with a private copy of the app that ends after an hour.

Off by default. Switch it on with BAGFINDER_DEMO=1.
The list of visitors lives in memory, so the demo must run as one process on one server.
"""

import json
import os
import secrets
import shutil
import tempfile
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from threading import Lock

from bagfinder import database

COOKIE = "demo_visitor"
STATION = "Köln Hbf"
MINUTES = 60
IDLE_MINUTES = 15  # when the demo is full, a visitor who did nothing for this long gives up their place
UNUSED_SECONDS = 60  # a place that was taken but never used, for example by a script, is free much sooner
MAX_VISITORS = 50
MAX_STORED_MB = 500  # all uploads together: on Cloud Run files live in memory
MAX_ADDED_BAGS = 10
MAX_PHOTOS = 3
MAX_FILE_MB = 10  # 3 x 10 MB stays below Cloud Run's limit of 32 MB per request
MAX_FILE_SIZE = MAX_FILE_MB * 1024 * 1024


@dataclass
class Visit:
    folder: Path
    started: float
    last_seen: float
    used: bool = False  # has the visitor opened a page after starting?
    requests: int = 0  # requests running right now
    over: bool = False

    def quiet_for_too_long(self, now: float) -> bool:
        limit = IDLE_MINUTES * 60 if self.used else UNUSED_SECONDS
        return now - self.last_seen >= limit


visits: dict[str, Visit] = {}
lock = Lock()
root: Path | None = None  # a new temporary folder each time the server starts


def is_on() -> bool:
    return os.environ.get("BAGFINDER_DEMO") == "1"


def starting_folder() -> Path:
    """The photos every visitor starts with, and bags.json with their stations."""
    return Path(os.environ.get("BAGFINDER_DEMO_BAGS", "demo"))


def starting_bags() -> list[dict]:
    return json.loads((starting_folder() / "bags.json").read_text())


def prepare() -> None:
    """Build the copy that each visitor gets. Doing it once keeps the start of a visit fast."""
    global root
    stop()
    root = Path(tempfile.mkdtemp(prefix="bagfinder-demo-"))
    template = root / "template"
    template.mkdir()
    db = database.connect(template / "bagfinder.db")
    try:
        database.add_clerk(db, f"demo@{database.DOMAIN}", secrets.token_hex(16), STATION)  # nobody knows this password
        for bag in starting_bags():
            photos = [(starting_folder() / name).read_bytes() for name in bag["photos"]]
            database.add_bag(db, {"station": bag["station"]}, photos, template / "photos")
    finally:
        db.close()


def stop() -> None:
    """Forget all visitors and delete everything they uploaded."""
    global root
    with lock:
        visits.clear()
        if root:
            shutil.rmtree(root, ignore_errors=True)
        root = None


def _remove(key: str) -> None:
    """Close a copy at once. If a request is still using it, that request deletes it when it is done."""
    visit = visits.pop(key)
    visit.over = True
    if visit.requests == 0:
        shutil.rmtree(visit.folder, ignore_errors=True)


def remove_ended() -> None:
    with lock:
        _remove_ended()


def _remove_ended() -> None:
    now = time.time()
    for key in [key for key, visit in visits.items() if now - visit.started >= MINUTES * 60]:
        _remove(key)


def start_visit() -> str:
    """Make a private copy and return the visitor's secret key."""
    with lock:
        _remove_ended()
        now = time.time()
        if len(visits) >= MAX_VISITORS:
            quiet = next((key for key, visit in visits.items() if visit.quiet_for_too_long(now)), None)
            if quiet is None:
                raise ValueError("The demo is busy. Please try again in a few minutes")
            _remove(quiet)
        folder = root / secrets.token_hex(16)
        # Links instead of copies: 50 visitors share one set of starting photos.
        shutil.copytree(root / "template" / "photos", folder / "photos", copy_function=os.link)
        shutil.copy(root / "template" / "bagfinder.db", folder)
        db = database.connect(folder / "bagfinder.db")
        try:
            with db:  # count the dates back from today, so the demo never looks old
                for number, bag in enumerate(starting_bags(), start=1):
                    found = date.today() - timedelta(days=bag["days_ago"])
                    db.execute("UPDATE bags SET found_on = ? WHERE id = ?", (found.isoformat(), number))
        finally:
            db.close()
        key = secrets.token_urlsafe(32)
        visits[key] = Visit(folder, started=now, last_seen=now)
        return key


def is_visiting(key: str | None) -> bool:
    with lock:
        _remove_ended()
        return (key or "") in visits


def enter(key: str | None) -> Visit | None:
    """Start using a visitor's copy, or None if the visit is unknown or over. Call leave() afterwards."""
    with lock:
        _remove_ended()
        visit = visits.get(key or "")
        if visit:
            visit.last_seen = time.time()
            visit.used = True
            visit.requests += 1
        return visit


def leave(visit: Visit) -> None:
    with lock:
        visit.requests -= 1
        if visit.over and visit.requests == 0:
            shutil.rmtree(visit.folder, ignore_errors=True)


def stored_mb() -> float:
    """Size of all uploads. The shared starting photos are links and hardly take space, so they do not count."""
    sizes = (file.stat() for file in root.glob("*/photos/*.jpg"))
    return sum(info.st_size for info in sizes if info.st_nlink == 1) / 1024**2


def lost_date() -> date | None:
    """In the demo the date is filled in: a week ago, so that all starting bags can be found."""
    return date.today() - timedelta(days=7) if is_on() else None


def clerk(db):
    return db.execute("SELECT * FROM clerks").fetchone()


def check_room_for_a_bag(db) -> None:
    added = db.execute("SELECT count(*) FROM bags").fetchone()[0] - len(starting_bags())
    if added >= MAX_ADDED_BAGS:
        raise ValueError(f"The demo allows {MAX_ADDED_BAGS} added bags per visitor")
    with lock:  # so that no copy is deleted while we count
        if stored_mb() >= MAX_STORED_MB:
            raise ValueError("The demo is busy and cannot store more photos. Please try again later")
