"""Store clerks, found bags and their photos in one SQLite file.

The rules from spec.md live here, so no web page can go around them.
A broken rule raises ValueError with a message we can show to the person.
"""

import hashlib
import hmac
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from bagfinder.embed import embed_image, load_image

DOMAIN = "bagfinder.example"
MAX_PHOTOS = 5
MAX_PIXELS = 50_000_000  # 50 megapixels, so a few huge photos cannot fill the memory
PHOTO_TYPES = ["JPEG", "PNG", "WEBP", "HEIF"]  # anything else is refused before it is decoded
EMBEDDING_SIZE = 768
LOGIN_HOURS = 12

TABLES = """
CREATE TABLE IF NOT EXISTS clerks (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    station TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS logins (
    key_hash TEXT PRIMARY KEY,
    clerk_id INTEGER NOT NULL REFERENCES clerks(id),
    ends_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bags (
    id INTEGER PRIMARY KEY,
    station TEXT NOT NULL,
    found_on TEXT NOT NULL,
    returned_on TEXT
);
CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY,
    bag_id INTEGER NOT NULL REFERENCES bags(id),
    file TEXT NOT NULL,
    embedding BLOB NOT NULL
);
"""


def connect(path) -> sqlite3.Connection:
    """Open the database file and create the tables the first time."""
    # The website may open and close a connection in different threads, but never uses it in two at once.
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row  # lets us write row["station"] instead of row[2]
    db.execute("PRAGMA foreign_keys = ON")  # a photo must belong to a bag that exists
    db.executescript(TABLES)
    return db


# --- Clerks ---

def hash_password(password: str, salt: str | None = None) -> str:
    """Scramble a password so it cannot be read back. The salt makes equal passwords look different."""
    salt = salt or secrets.token_hex(16)
    scrambled = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}${scrambled.hex()}"


NOBODY = hash_password(secrets.token_hex(16))  # compared against when the email is unknown


def clean_email(email: str) -> str:
    """Lowercase the email and refuse anything outside the organisation."""
    email = email.strip().lower()
    name, _, domain = email.partition("@")
    if not name or domain != DOMAIN:
        raise ValueError(f"Please use your @{DOMAIN} email")
    return email


def add_clerk(db, email: str, password: str, station: str) -> int:
    """Create a clerk account. Only we do this, there is no public sign-up."""
    email, station = clean_email(email), station.strip()
    if len(password) < 8:
        raise ValueError("The password needs at least 8 characters")
    if not station:
        raise ValueError("A clerk needs a station")
    try:
        with db:
            return db.execute("INSERT INTO clerks (email, password_hash, station) VALUES (?, ?, ?)",
                              (email, hash_password(password), station)).lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("This email already has an account") from None


def log_in(db, email: str, password: str) -> sqlite3.Row:
    """Return the clerk, or refuse without saying whether the email or the password was wrong."""
    clerk = db.execute("SELECT * FROM clerks WHERE email = ?", (clean_email(email),)).fetchone()
    # An unknown email does the slow scrambling once too, so the waiting time gives nothing away.
    stored = clerk["password_hash"] if clerk else NOBODY
    correct = hmac.compare_digest(hash_password(password, salt=stored.split("$")[0]), stored)
    if clerk is None or not correct:
        raise ValueError("Wrong email or password")
    return clerk


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def start_login(db, clerk) -> str:
    """Give the browser a random key that proves the clerk logged in. We store only its hash."""
    key = secrets.token_urlsafe(32)
    now = datetime.now()
    with db:
        db.execute("DELETE FROM logins WHERE ends_at <= ?", (now.isoformat(),))
        db.execute("INSERT INTO logins VALUES (?, ?, ?)",
                   (hash_key(key), clerk["id"], (now + timedelta(hours=LOGIN_HOURS)).isoformat()))
    return key


def clerk_from_key(db, key: str | None) -> sqlite3.Row | None:
    """Return the logged-in clerk, or None if the key is missing, unknown or too old."""
    return db.execute("""SELECT clerks.* FROM clerks JOIN logins ON logins.clerk_id = clerks.id
                         WHERE logins.key_hash = ? AND logins.ends_at > ?""",
                      (hash_key(key or ""), datetime.now().isoformat())).fetchone()


def end_login(db, key: str | None) -> None:
    with db:
        db.execute("DELETE FROM logins WHERE key_hash = ?", (hash_key(key or ""),))


# --- Bags ---

def open_upload(upload: bytes):
    """Turn an uploaded file into a picture, or say clearly that it is not a photo."""
    try:
        with Image.open(BytesIO(upload), formats=PHOTO_TYPES) as image:
            pixels = image.width * image.height  # known before the photo is decoded
    except Exception:  # Pillow raises many different errors for broken files
        raise ValueError("One of the files is not a photo we can open") from None
    if pixels > MAX_PIXELS:
        raise ValueError("One of the photos is larger than 50 megapixels")
    try:
        image = load_image(BytesIO(upload))
    except Exception:
        raise ValueError("One of the files is not a photo we can open") from None
    image.thumbnail((1600, 1600))
    return image


def add_bag(db, clerk, uploads: list[bytes], folder, found_on: date | None = None) -> int:
    """Save a found bag with 1 to 5 photos. If anything goes wrong, nothing is saved."""
    found_on = found_on or date.today()
    if found_on > date.today():
        raise ValueError("The date found cannot be in the future")
    if not 1 <= len(uploads) <= MAX_PHOTOS:
        raise ValueError(f"Please add 1 to {MAX_PHOTOS} photos")

    images = [open_upload(upload) for upload in uploads]

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    try:
        with db:  # all rows are saved together, or none
            bag_id = db.execute("INSERT INTO bags (station, found_on) VALUES (?, ?)",
                                (clerk["station"], found_on.isoformat())).lastrowid
            for image in images:
                # A new JPEG opens in every browser and drops hidden data such as the GPS position.
                path = folder / f"{secrets.token_hex(16)}.jpg"
                saved.append(path)
                image.info.clear()
                image.save(path, "JPEG", quality=90)
                vector = np.asarray(embed_image(path), dtype=np.float32)
                db.execute("INSERT INTO photos (bag_id, file, embedding) VALUES (?, ?, ?)",
                           (bag_id, path.name, vector.tobytes()))
        return bag_id
    except BaseException:
        for path in saved:
            path.unlink(missing_ok=True)
        raise


def mark_returned(db, clerk, bag_id: int) -> None:
    """Take a bag out of the search. Only a clerk at the bag's own station can do this."""
    bag = db.execute("SELECT * FROM bags WHERE id = ?", (bag_id,)).fetchone()
    if bag is None:
        raise ValueError("This bag does not exist")
    if bag["station"] != clerk["station"]:
        raise ValueError(f"This bag is at {bag['station']}, so only a clerk there can return it")
    if bag["returned_on"]:
        raise ValueError("This bag was already returned")
    with db:
        db.execute("UPDATE bags SET returned_on = ? WHERE id = ?", (date.today().isoformat(), bag_id))


def bags_at_station(db, station: str) -> list[dict]:
    """Bags waiting at one station, newest first, each with its first photo."""
    rows = db.execute("""SELECT bags.id, bags.found_on, min(photos.id), photos.file FROM bags
                         JOIN photos ON photos.bag_id = bags.id
                         WHERE bags.station = ? AND bags.returned_on IS NULL
                         GROUP BY bags.id ORDER BY bags.id DESC""", (station,)).fetchall()
    return [dict(row) for row in rows]


def bag_details(db, bag_id: int) -> dict:
    """What a passenger may see about a bag: its first photo, station and date found."""
    return dict(db.execute("""SELECT bags.id, bags.station, bags.found_on, photos.file FROM bags
                              JOIN photos ON photos.bag_id = bags.id
                              WHERE bags.id = ? ORDER BY photos.id LIMIT 1""", (bag_id,)).fetchone())


def photo_is_visible(db, file: str) -> bool:
    """Only photos of bags that are not returned may be shown."""
    return db.execute("""SELECT 1 FROM photos JOIN bags ON bags.id = photos.bag_id
                         WHERE photos.file = ? AND bags.returned_on IS NULL""", (file,)).fetchone() is not None


def photos_to_search(db, lost_on: date | None) -> tuple[np.ndarray, list[int]]:
    """Return the embeddings and bag numbers that rank_bags needs, one per photo.

    Only bags that are not returned and were found from 1 day before the lost date.
    """
    if lost_on is None:
        raise ValueError("Please enter the date you lost your bag")
    rows = db.execute("""SELECT photos.bag_id, photos.embedding FROM photos JOIN bags ON bags.id = photos.bag_id
                         WHERE bags.returned_on IS NULL AND bags.found_on >= date(?, '-1 day')
                         ORDER BY photos.id""", (lost_on.isoformat(),)).fetchall()
    vectors = np.frombuffer(b"".join(row["embedding"] for row in rows), dtype=np.float32)
    return vectors.reshape(-1, EMBEDDING_SIZE), [row["bag_id"] for row in rows]
