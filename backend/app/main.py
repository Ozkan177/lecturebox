import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ValidationError

from .auth import User, get_current_user
from .callback import SignatureError, get_callback_key, verify
from .config import get_settings
from .storage import Storage, get_storage
from .store import NoteStore, get_store, iso

log = logging.getLogger("lecturebox")

app = FastAPI(title="LectureBox API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)


class CreateNoteRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    course: str = Field(min_length=1, max_length=100)
    filename: str = Field(min_length=5, max_length=255, pattern=r"(?i)\.pdf$")


class ProcessedCallback(BaseModel):
    noteId: str = Field(min_length=1, max_length=64)
    status: Literal["ready", "failed"]
    pageCount: int = Field(default=0, ge=0)
    sizeBytes: int = Field(default=0, ge=0)
    preview: str = ""
    error: str | None = None


def to_api(note: dict) -> dict:
    """Map a stored note to the contract's Note object (camelCase, fixed keys)."""
    return {
        "id": note["id"],
        "title": note["title"],
        "course": note["course"],
        "ownerName": note["ownerName"],
        "status": note["status"],
        "sizeBytes": note.get("sizeBytes", 0),
        "pageCount": note.get("pageCount", 0),
        "preview": note.get("preview", ""),
        "createdAt": iso(note["createdAt"]),
        "processedAt": iso(note.get("processedAt")),
    }


def require_storage(storage: Storage | None = Depends(get_storage)) -> Storage:
    if storage is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Upload storage is not configured")
    return storage


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/notes")
def list_notes(
    _user: User = Depends(get_current_user),
    store: NoteStore = Depends(get_store),
) -> dict:
    notes = sorted(store.list_notes(), key=lambda n: n["createdAt"], reverse=True)
    return {"notes": [to_api(n) for n in notes]}


@app.post("/notes", status_code=201)
def create_note(
    body: CreateNoteRequest,
    user: User = Depends(get_current_user),
    store: NoteStore = Depends(get_store),
    storage: Storage = Depends(require_storage),
) -> dict:
    note_id = uuid.uuid4().hex
    # Sign the upload first so a failing AWS role exchange does not leave an orphan note behind.
    upload = storage.presigned_upload(note_id)
    data = {
        "title": body.title.strip(),
        "course": body.course.strip(),
        "filename": body.filename,
        "ownerId": user.id,
        "ownerName": user.name,
        "status": "pending",
        "sizeBytes": 0,
        "pageCount": 0,
        "preview": "",
        "createdAt": datetime.now(timezone.utc),
        "processedAt": None,
    }
    note = store.create_note(note_id, data)
    return {"note": to_api(note), "upload": upload}


@app.get("/notes/{note_id}/download")
def download_note(
    note_id: str,
    _user: User = Depends(get_current_user),
    store: NoteStore = Depends(get_store),
    storage: Storage = Depends(require_storage),
) -> dict:
    note = store.get_note(note_id)
    if note is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    return {"url": storage.presigned_download(note_id, note.get("filename") or f"{note_id}.pdf")}


@app.post("/internal/processed")
async def processed(request: Request, store: NoteStore = Depends(get_store)) -> dict:
    key = get_callback_key()
    if not key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Callback key is not configured")

    raw = await request.body()
    try:
        verify(key, request.headers.get("X-Timestamp"), request.headers.get("X-Signature"), raw)
    except SignatureError as exc:
        log.warning("rejected callback: %s", exc)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid signature") from None

    try:
        cb = ProcessedCallback.model_validate(json.loads(raw))
    except (ValueError, ValidationError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid callback body") from None

    updated = store.update_note(
        cb.noteId,
        {
            "status": cb.status,
            "pageCount": cb.pageCount,
            "sizeBytes": cb.sizeBytes,
            "preview": cb.preview[:300],
            "error": cb.error,
            "processedAt": datetime.now(timezone.utc),
        },
    )
    if not updated:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    return {"ok": True}
