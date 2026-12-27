"""REST API and web page. Run with: python -m archive_explorer"""
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, FastAPI, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .archive import Archive, Duplicate, Invalid, NotFound
from .export import to_csv, to_ead, to_rico
from .ocr import MAX_CHARACTERS, UnreadableFile

MAX_BYTES = 20 * 1024 * 1024
STATIC = Path(__file__).parent / "static"
# The browser may only run our own files: a second barrier if some text ever reached the page as HTML.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

Kind = Literal["PER", "LOC", "ORG"]
Name = Annotated[str, Field(min_length=1, max_length=200)]


class NewText(BaseModel):
    text: str = Field(max_length=MAX_CHARACTERS)


class NewName(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    label: Literal["PER", "LOC", "ORG", "DATE"]
    entity: Name | None = None


class NameChange(BaseModel):
    status: Literal["suggested", "accepted", "rejected"] | None = None
    label: Literal["PER", "LOC", "ORG", "DATE"] | None = None
    entity: Name | None = None


class Merge(BaseModel):
    label: Kind
    name: Name
    target: Name


class Spelling(BaseModel):
    label: Kind
    name: Name


class Reviewed(BaseModel):
    reviewed: bool


class Filters(BaseModel):
    """Filters shared by the list of documents and by the network."""
    kind: str | None = Field(None, max_length=30)
    year_from: int | None = Field(None, ge=1, le=9999)
    year_to: int | None = Field(None, ge=1, le=9999)
    reviewed: bool | None = None
    name: list[str] = Field(default=[], max_length=10, description='"PER:Carlo Bellini", can be repeated')

    def options(self):
        names = [tuple(name.split(":", 1)) for name in self.name if ":" in name]
        return {"kind": self.kind, "year_from": self.year_from, "year_to": self.year_to,
                "reviewed": self.reviewed, "names": names}


class Question(Filters):
    q: str = Field("", max_length=300)
    mode: Literal["meaning", "words"] = "meaning"
    order: Literal["date", "added", "doubtful"] = "date"
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0)


class NetworkQuestion(Filters):
    limit: int = Field(60, ge=1, le=300)


def error(status, message, **more):
    return JSONResponse({"detail": message, **more}, status_code=status, headers=SECURITY_HEADERS)


def open_archive(request: Request):
    return request.app.state.archive


OpenArchive = Annotated[Archive, Depends(open_archive)]
router = APIRouter(prefix="/api")


# ---------------------------------------------------------- documents

@router.get("/overview")
def overview(archive: OpenArchive):
    return archive.overview()


@router.get("/documents")
def search(archive: OpenArchive, question: Annotated[Question, Query()]):
    """Search and filter. Without a question it lists all documents."""
    return archive.search(question.q, question.mode, question.limit, question.offset, question.order,
                            **question.options())


@router.post("/documents", status_code=201)
def upload(archive: OpenArchive, file: UploadFile):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return error(413, "The file is larger than 20 MB")
    name = (file.filename or "document").replace("\\", "/").rsplit("/", 1)[-1][:200]
    return {"id": archive.add(name, data)}


@router.get("/documents/{doc_id}")
def document(archive: OpenArchive, doc_id: int):
    return archive.document(doc_id)


@router.delete("/documents/{doc_id}", status_code=204)
def delete(archive: OpenArchive, doc_id: int):
    archive.delete(doc_id)


@router.get("/documents/{doc_id}/pages/{number}")
def page_image(archive: OpenArchive, doc_id: int, number: int):
    return Response(archive.page_image(doc_id, number), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=86400"})


@router.get("/documents/{doc_id}/history")
def history(archive: OpenArchive, doc_id: int):
    return archive.history(doc_id)


@router.put("/documents/{doc_id}/text")
def correct_text(archive: OpenArchive, doc_id: int, new: NewText):
    archive.correct_text(doc_id, new.text)
    return archive.document(doc_id)


@router.delete("/documents/{doc_id}/text")
def restore_text(archive: OpenArchive, doc_id: int):
    """Go back to the text read by the OCR."""
    archive.restore_text(doc_id)
    return archive.document(doc_id)


@router.put("/documents/{doc_id}/reviewed")
def set_reviewed(archive: OpenArchive, doc_id: int, change: Reviewed):
    archive.set_reviewed(doc_id, change.reviewed)
    return archive.document(doc_id)


@router.put("/documents/{doc_id}/description")
def set_description(archive: OpenArchive, doc_id: int, values: dict[str, Annotated[str, Field(max_length=5000)]]):
    if doc_id < 1:
        raise NotFound("Document not found")
    archive.set_description(doc_id, values)
    return archive.document(doc_id)


# ---------------------------------------------------------- names in a document

@router.post("/documents/{doc_id}/names", status_code=201)
def add_name(archive: OpenArchive, doc_id: int, new: NewName):
    archive.add_mention(doc_id, new.start, new.end, new.label, new.entity)
    return archive.document(doc_id)


@router.patch("/documents/{doc_id}/names/{name_id}")
def change_name(archive: OpenArchive, doc_id: int, name_id: int, change: NameChange):
    archive.update_mention(doc_id, name_id, change.status, change.label, change.entity)
    return archive.document(doc_id)


@router.post("/documents/{doc_id}/names/accept")
def accept_all(archive: OpenArchive, doc_id: int):
    archive.accept_all(doc_id)
    return archive.document(doc_id)


# ---------------------------------------------------------- names in the whole archive

@router.get("/names")
def names(archive: OpenArchive):
    return archive.entities()


@router.post("/names/merge", status_code=204)
def merge(archive: OpenArchive, change: Merge):
    """Join two names, or rename one."""
    archive.merge(change.label, change.name, change.target)


@router.post("/names/separate", status_code=204)
def separate(archive: OpenArchive, spelling: Spelling):
    """Stop linking a spelling to another name."""
    archive.separate(spelling.label, spelling.name)


@router.get("/decisions")
def decisions(archive: OpenArchive):
    return archive.decisions()


@router.delete("/decisions", status_code=204)
def forget_decision(archive: OpenArchive, label: Kind, name: str):
    archive.forget_decision(label, name)


@router.get("/network")
def network(archive: OpenArchive, question: Annotated[NetworkQuestion, Query()]):
    return archive.graph(question.limit, **question.options())


# ---------------------------------------------------------- the fonds, and export

@router.get("/fonds")
def fonds(archive: OpenArchive):
    return archive.fonds()


@router.put("/fonds")
def set_fonds(archive: OpenArchive, values: dict[str, Annotated[str, Field(max_length=5000)]]):
    archive.set_description(0, values)
    return archive.fonds()


@router.get("/export/{format}")
def export(archive: OpenArchive, format: Literal["rico", "ead", "csv"], only_accepted: bool = False,
           base: Annotated[str, Query(pattern=r"^https?://[\w./:%~-]+/$")] = "http://example.org/archive/"):
    """base: the start of the web addresses used in the linked data."""
    data = archive.for_export(only_accepted)
    content, media_type, name = {
        "rico": lambda: (to_rico(data, base), "text/turtle", "archive.ttl"),
        "ead": lambda: (to_ead(data), "application/xml", "archive-ead3.xml"),
        "csv": lambda: ("\ufeff" + to_csv(data), "text/csv", "archive.csv"),  # the mark helps Excel
    }[format]()
    return Response(content, media_type=f"{media_type}; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


# ---------------------------------------------------------- the program

def create_app(database=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.archive = Archive(database or os.environ.get("ARCHIVE_DB", "archive.db"))
        yield
        app.state.archive.close()

    app = FastAPI(title="Archive Explorer", version=__version__, lifespan=lifespan)

    # ---------------------------------------------------------- safety and errors

    @app.middleware("http")
    async def protect(request: Request, call_next):
        # There is no login, so another web site open in the same browser must not change the archive.
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return error(403, "Changes are only accepted from the page of this program")
        if int(request.headers.get("content-length") or 0) > MAX_BYTES + 100_000:  # some room for the form
            return error(413, "The file is larger than 20 MB")
        response = await call_next(request)
        if not request.url.path.startswith("/docs"):  # the API documentation loads files from a CDN
            response.headers.update(SECURITY_HEADERS)
        return response

    @app.exception_handler(NotFound)
    def not_found(request, problem):
        return error(404, str(problem))

    @app.exception_handler(Duplicate)
    def duplicate(request, problem):
        return error(409, str(problem), id=problem.doc_id)

    @app.exception_handler(Invalid)
    @app.exception_handler(UnreadableFile)
    def bad_request(request, problem):
        return error(400, str(problem))

    # ---------------------------------------------------------- web page

    app.include_router(router)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
