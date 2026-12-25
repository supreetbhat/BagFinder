"""The website. It only passes requests on: the rules live in database.py.

Start it with: uv run uvicorn bagfinder.web:app
"""

import os
from contextlib import asynccontextmanager
from datetime import date
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi import Path as UrlPath
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from bagfinder import database, demo
from bagfinder.embed import embed_image, embed_text, load_model
from bagfinder.search import close_matches, rank_bags

MAX_FILE_MB = 20  # more than a normal phone photo
MAX_FILE_SIZE = MAX_FILE_MB * 1024 * 1024
# How far below the best bag a bag may score and still be shown. Each kind of search has its own
# range of scores, so each has its own limit (measured in results.md).
PHOTO_GAP, TEXT_GAP, BOTH_GAP = 0.10, 0.05, 0.20
MAX_TEXT = 230  # the model reads only 64 word pieces, which is about this many letters
COOKIE = "clerk_key"
TEXT_WEIGHT = 2  # photo scores vary about twice as much between bags as text scores (results.md)
model_lock = Lock()  # the model handles one bag at a time


@asynccontextmanager
async def lifespan(app):
    load_model()  # slow, so do it once at the start and not during the first upload
    if demo.is_on():
        demo.prepare()
    yield
    demo.stop()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
pages = Jinja2Templates(directory=Path(__file__).parent / "templates")
pages.env.globals["demo_mode"] = demo.is_on
pages.env.globals["max_text"] = MAX_TEXT


def data_folder() -> Path:
    folder = Path(os.environ.get("BAGFINDER_DATA", "data"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def current_folder(visitor: Annotated[str | None, Cookie(alias=demo.COOKIE)] = None):
    """Normally one folder for everybody. In the demo every visitor has their own."""
    if not demo.is_on():
        yield data_folder()
        return
    visit = demo.enter(visitor)
    if visit is None:
        raise HTTPException(303, headers={"Location": "/demo"})
    try:
        yield visit.folder
    finally:
        demo.leave(visit)


Folder = Annotated[Path, Depends(current_folder)]


def open_db(folder: Folder):
    db = database.connect(folder / "bagfinder.db")
    try:
        yield db
    finally:
        db.close()


Db = Annotated[object, Depends(open_db)]
Key = Annotated[str | None, Cookie(alias=COOKIE)]


def logged_in_clerk(db: Db, key: Key = None):
    """Every clerk page asks for this first. Without a valid login you land on the login page."""
    if demo.is_on():
        return demo.clerk(db)  # safe: this visitor's database holds nobody else's bags
    clerk = database.clerk_from_key(db, key)
    if clerk is None:
        raise HTTPException(303, headers={"Location": "/clerk/login"})
    return clerk


Clerk = Annotated[object, Depends(logged_in_clerk)]


def photo_limits() -> tuple[int, int]:
    """How many photos per bag, and how large each file may be."""
    return (demo.MAX_PHOTOS, demo.MAX_FILE_SIZE) if demo.is_on() else (database.MAX_PHOTOS, MAX_FILE_SIZE)


def too_large(size: int) -> bool:
    return size > photo_limits()[1]


def too_large_message() -> str:
    return f"One of the photos is larger than {demo.MAX_FILE_MB if demo.is_on() else MAX_FILE_MB} MB"


def clerk_page(request, db, clerk, error=None):
    bags = database.bags_at_station(db, clerk["station"])
    return pages.TemplateResponse(request, "clerk.html", {"clerk": clerk, "bags": bags, "error": error,
                                                          "max_photos": photo_limits()[0]},
                                  status_code=400 if error else 200)


# --- Passenger: no login ---

def read_lost_date(text: str) -> date:
    try:
        lost_on = date.fromisoformat(text.strip())
    except ValueError:
        raise ValueError("Please enter the date you lost your bag") from None
    if lost_on > date.today():
        raise ValueError("The date you lost your bag cannot be in the future")
    return lost_on


def search_vector(photo: bytes | None, text: str):
    """Turn a photo, a description or both into one embedding for rank_bags."""
    with model_lock:  # opening photos needs a lot of memory too, so also one at a time
        if photo is not None:
            database.open_upload(photo)  # a clear message if it is not a photo
        if photo is None:
            return embed_text(text)
        vector = embed_image(BytesIO(photo))  # read from memory: the search photo is never saved
        return vector + TEXT_WEIGHT * embed_text(text) if text else vector


@app.get("/")
def search_page(request: Request, folder: Folder):
    return pages.TemplateResponse(request, "search.html", {"today": date.today(), "lost_on": demo.lost_date()})


@app.post("/")
def search(request: Request, db: Db, photo: Annotated[UploadFile | str | None, File()] = None,
           text: Annotated[str, Form()] = "", lost_on: Annotated[str, Form()] = ""):
    text = text.strip().replace("\r\n", "\n")  # browsers send every new line as two characters
    shown = {"today": date.today(), "text": text[:MAX_TEXT], "lost_on": lost_on}
    has_photo = photo is not None and not isinstance(photo, str) and bool(photo.filename)
    try:
        if not has_photo and not text:
            raise ValueError("Please describe your bag")
        if len(text) > MAX_TEXT:
            raise ValueError(f"Please describe your bag in at most {MAX_TEXT} characters")
        day = read_lost_date(lost_on)
        if has_photo and too_large(photo.size):
            raise ValueError(too_large_message())
        vector = search_vector(photo.file.read() if has_photo else None, text)
        vectors, bag_ids = database.photos_to_search(db, day)
    except ValueError as error:
        return pages.TemplateResponse(request, "search.html", {**shown, "error": str(error)}, status_code=400)
    gap = BOTH_GAP if has_photo and text else PHOTO_GAP if has_photo else TEXT_GAP
    matches = close_matches(rank_bags(vector, vectors, bag_ids), gap)
    bags = [database.bag_details(db, bag) for bag, _ in matches]
    return pages.TemplateResponse(request, "search.html", {**shown, "bags": bags})


# --- Clerk: login needed ---

@app.get("/clerk/login")
def login_page(request: Request):
    if demo.is_on():
        return RedirectResponse("/demo", 303)
    return pages.TemplateResponse(request, "login.html", {})


@app.post("/clerk/login")
def log_in(request: Request, db: Db, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = ""):
    if demo.is_on():
        return RedirectResponse("/demo", 303)
    try:
        clerk = database.log_in(db, email, password)
    except ValueError as error:
        return pages.TemplateResponse(request, "login.html", {"error": str(error), "email": email}, status_code=400)
    response = RedirectResponse("/clerk", 303)
    # httponly: scripts cannot read the key. samesite: other websites cannot use it.
    response.set_cookie(COOKIE, database.start_login(db, clerk), max_age=database.LOGIN_HOURS * 3600,
                        httponly=True, samesite="lax", secure=request.url.scheme == "https")
    return response


@app.post("/clerk/logout")
def log_out(db: Db, key: Key = None):
    database.end_login(db, key)
    response = RedirectResponse("/clerk/login", 303)
    response.delete_cookie(COOKIE)
    return response


@app.get("/clerk")
def show_clerk_page(request: Request, db: Db, clerk: Clerk):
    return clerk_page(request, db, clerk)


@app.post("/clerk/bags")
def add_bag(request: Request, db: Db, clerk: Clerk, folder: Folder, photos: Annotated[list[UploadFile | str], File()] = []):
    # A form sent without choosing a photo contains one empty entry, so skip those.
    files = [photo for photo in photos if not isinstance(photo, str) and photo.filename]
    try:
        if any(too_large(photo.size) for photo in files):
            raise ValueError(too_large_message())
        if len(files) > photo_limits()[0]:  # check before reading them all into memory
            raise ValueError(f"Please add 1 to {photo_limits()[0]} photos")
        with model_lock:
            if demo.is_on():
                demo.check_room_for_a_bag(db)  # inside the lock, so two quick clicks cannot both pass
            database.add_bag(db, clerk, [photo.file.read() for photo in files], folder / "photos")
    except ValueError as error:
        return clerk_page(request, db, clerk, str(error))
    return RedirectResponse("/clerk", 303)  # so that reloading the page does not add the bag again


@app.post("/clerk/bags/{bag_id}/returned")
def mark_returned(request: Request, db: Db, clerk: Clerk,
                  bag_id: Annotated[int, UrlPath(ge=1, lt=2**63)]):  # the largest number SQLite can store
    try:
        database.mark_returned(db, clerk, bag_id)
    except ValueError as error:
        return clerk_page(request, db, clerk, str(error))
    return RedirectResponse("/clerk", 303)


@app.get("/photos/{file}")
def show_photo(db: Db, folder: Folder, file: str):
    path = folder / "photos" / file
    if not database.photo_is_visible(db, file) or not path.exists():
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, media_type="image/jpeg")


# --- Public demo ---

@app.get("/demo")
def demo_page(request: Request):
    if not demo.is_on():
        raise HTTPException(404)
    demo.remove_ended()
    return pages.TemplateResponse(request, "demo.html", {"station": demo.STATION})


@app.post("/demo")
def start_demo(request: Request, role: Annotated[str, Form()] = "passenger",
               visitor: Annotated[str | None, Cookie(alias=demo.COOKIE)] = None):
    if not demo.is_on():
        raise HTTPException(404)
    response = RedirectResponse("/clerk" if role == "clerk" else "/", 303)
    if not demo.is_visiting(visitor):  # changing sides keeps your copy
        try:
            key = demo.start_visit()
        except ValueError as error:
            return pages.TemplateResponse(request, "demo.html", {"station": demo.STATION, "error": str(error)},
                                          status_code=503)
        response.set_cookie(demo.COOKIE, key, max_age=demo.MINUTES * 60, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")
    return response
