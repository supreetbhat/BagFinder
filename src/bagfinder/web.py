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
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from bagfinder import database
from bagfinder.embed import embed_image, embed_text, load_model
from bagfinder.search import rank_bags

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB, more than a normal phone photo
COOKIE = "clerk_key"
TEXT_WEIGHT = 2  # photo scores vary about twice as much between bags as text scores (results.md)
model_lock = Lock()  # the model handles one bag at a time


@asynccontextmanager
async def lifespan(app):
    load_model()  # slow, so do it once at the start and not during the first upload
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
pages = Jinja2Templates(directory=Path(__file__).parent / "templates")


def data_folder() -> Path:
    folder = Path(os.environ.get("BAGFINDER_DATA", "data"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def open_db():
    db = database.connect(data_folder() / "bagfinder.db")
    try:
        yield db
    finally:
        db.close()


Db = Annotated[object, Depends(open_db)]
Key = Annotated[str | None, Cookie(alias=COOKIE)]


def logged_in_clerk(db: Db, key: Key = None):
    """Every clerk page asks for this first. Without a valid login you land on the login page."""
    clerk = database.clerk_from_key(db, key)
    if clerk is None:
        raise HTTPException(303, headers={"Location": "/clerk/login"})
    return clerk


Clerk = Annotated[object, Depends(logged_in_clerk)]


def clerk_page(request, db, clerk, error=None):
    bags = database.bags_at_station(db, clerk["station"])
    return pages.TemplateResponse(request, "clerk.html", {"clerk": clerk, "bags": bags, "error": error,
                                                          "max_photos": database.MAX_PHOTOS},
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
    if photo is not None:
        database.open_upload(photo)  # a clear message if it is not a photo
    with model_lock:
        if photo is None:
            return embed_text(text)
        vector = embed_image(BytesIO(photo))  # read from memory: the search photo is never saved
        return vector + TEXT_WEIGHT * embed_text(text) if text else vector


@app.get("/")
def search_page(request: Request):
    return pages.TemplateResponse(request, "search.html", {"today": date.today()})


@app.post("/")
def search(request: Request, db: Db, photo: Annotated[UploadFile | str | None, File()] = None,
           text: Annotated[str, Form()] = "", lost_on: Annotated[str, Form()] = ""):
    text = text.strip()
    shown = {"today": date.today(), "text": text, "lost_on": lost_on}
    has_photo = photo is not None and not isinstance(photo, str) and bool(photo.filename)
    try:
        if not has_photo and not text:
            raise ValueError("Please describe your bag")
        day = read_lost_date(lost_on)
        if has_photo and photo.size > MAX_FILE_SIZE:
            raise ValueError("The photo is larger than 20 MB")
        vector = search_vector(photo.file.read() if has_photo else None, text)
        vectors, bag_ids = database.photos_to_search(db, day)
    except ValueError as error:
        return pages.TemplateResponse(request, "search.html", {**shown, "error": str(error)}, status_code=400)
    bags = [database.bag_details(db, bag) for bag, _ in rank_bags(vector, vectors, bag_ids)]
    return pages.TemplateResponse(request, "search.html", {**shown, "bags": bags})


# --- Clerk: login needed ---

@app.get("/clerk/login")
def login_page(request: Request):
    return pages.TemplateResponse(request, "login.html", {})


@app.post("/clerk/login")
def log_in(request: Request, db: Db, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = ""):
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
def add_bag(request: Request, db: Db, clerk: Clerk, photos: Annotated[list[UploadFile | str], File()] = []):
    # A form sent without choosing a photo contains one empty entry, so skip those.
    files = [photo for photo in photos if not isinstance(photo, str) and photo.filename]
    try:
        if any(photo.size > MAX_FILE_SIZE for photo in files):
            raise ValueError("One of the photos is larger than 20 MB")
        if len(files) > database.MAX_PHOTOS:  # check before reading them all into memory
            raise ValueError(f"Please add 1 to {database.MAX_PHOTOS} photos")
        with model_lock:
            database.add_bag(db, clerk, [photo.file.read() for photo in files], data_folder() / "photos")
    except ValueError as error:
        return clerk_page(request, db, clerk, str(error))
    return RedirectResponse("/clerk", 303)  # so that reloading the page does not add the bag again


@app.post("/clerk/bags/{bag_id}/returned")
def mark_returned(request: Request, db: Db, clerk: Clerk, bag_id: int):
    try:
        database.mark_returned(db, clerk, bag_id)
    except ValueError as error:
        return clerk_page(request, db, clerk, str(error))
    return RedirectResponse("/clerk", 303)


@app.get("/photos/{file}")
def show_photo(db: Db, file: str):
    path = data_folder() / "photos" / file
    if not database.photo_is_visible(db, file) or not path.exists():
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, media_type="image/jpeg")
