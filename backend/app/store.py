"""Note persistence. Firestore in production, an in-memory store in tests."""

from datetime import datetime
from functools import lru_cache
from typing import Protocol

from .config import get_settings

COLLECTION = "notes"


class NoteStore(Protocol):
    def list_notes(self) -> list[dict]: ...
    def create_note(self, note_id: str, data: dict) -> dict: ...
    def get_note(self, note_id: str) -> dict | None: ...
    def update_note(self, note_id: str, fields: dict) -> bool: ...


class FirestoreNoteStore:
    def __init__(self, project_id: str):
        from google.cloud import firestore  # imported lazily so tests do not need GCP credentials

        self._collection = firestore.Client(project=project_id or None).collection(COLLECTION)
        self._desc = firestore.Query.DESCENDING

    def list_notes(self) -> list[dict]:
        docs = self._collection.order_by("createdAt", direction=self._desc).limit(200).stream()
        return [{**doc.to_dict(), "id": doc.id} for doc in docs]

    def create_note(self, note_id: str, data: dict) -> dict:
        self._collection.document(note_id).create(data)
        return {**data, "id": note_id}

    def get_note(self, note_id: str) -> dict | None:
        doc = self._collection.document(note_id).get()
        return {**doc.to_dict(), "id": doc.id} if doc.exists else None

    def update_note(self, note_id: str, fields: dict) -> bool:
        from google.api_core.exceptions import NotFound

        try:
            self._collection.document(note_id).update(fields)
            return True
        except NotFound:
            return False


@lru_cache
def get_store() -> NoteStore:
    return FirestoreNoteStore(get_settings().gcp_project_id)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")
