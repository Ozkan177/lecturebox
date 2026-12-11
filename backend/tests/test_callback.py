import json
import time
from datetime import datetime, timezone

import pytest

from app.callback import SignatureError, sign, verify

KEY = "lecturebox-test-key"

# Shared test vector with functions/pdf_processor (the Lambda must produce the same signature).
VECTOR_TS = "1765000000"
VECTOR_BODY = (
    b'{"noteId":"abc123","status":"ready","pageCount":12,"sizeBytes":123456,"preview":"Hello","error":null}'
)
VECTOR_SIG = "86309e509e1673409f00f0737463e9d59b4ee7fce35deb5bffacd5466aac6cc0"


def test_shared_vector():
    assert sign(KEY, VECTOR_TS, VECTOR_BODY) == VECTOR_SIG
    verify(KEY, VECTOR_TS, VECTOR_SIG, VECTOR_BODY, now=int(VECTOR_TS) + 10)


@pytest.mark.parametrize(
    "ts_offset, sig, reason",
    [
        (0, "0" * 64, "bad signature"),
        (-301, None, "too old"),
        (301, None, "too far in the future"),
    ],
)
def test_verify_rejects(ts_offset, sig, reason):
    now = time.time()
    ts = str(int(now) + ts_offset)
    signature = sig or sign(KEY, ts, b"{}")
    with pytest.raises(SignatureError):
        verify(KEY, ts, signature, b"{}", now=now)


def test_verify_rejects_missing_headers():
    with pytest.raises(SignatureError):
        verify(KEY, None, None, b"{}")


def test_verify_rejects_tampered_body():
    ts = str(int(time.time()))
    with pytest.raises(SignatureError):
        verify(KEY, ts, sign(KEY, ts, b'{"a":1}'), b'{"a":2}')


# --------------------------------------------------------------------------- endpoint


@pytest.fixture
def callback_env(monkeypatch):
    monkeypatch.setenv("CALLBACK_KEY", KEY + "\n")  # trailing newline must be ignored


def post_signed(client, payload: dict, key=KEY, ts=None):
    body = json.dumps(payload).encode()
    ts = ts or str(int(time.time()))
    return client.post(
        "/internal/processed",
        content=body,
        headers={"Content-Type": "application/json", "X-Timestamp": ts, "X-Signature": sign(key, ts, body)},
    )


@pytest.fixture
def pending_note(store):
    store.create_note(
        "abc123",
        {"title": "t", "course": "c", "ownerName": "o", "status": "pending",
         "createdAt": datetime.now(timezone.utc), "processedAt": None},
    )
    return "abc123"


def test_callback_marks_note_ready(client, store, callback_env, pending_note):
    r = post_signed(client, {"noteId": pending_note, "status": "ready", "pageCount": 12,
                             "sizeBytes": 123456, "preview": "x" * 500, "error": None})
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    note = store.notes[pending_note]
    assert note["status"] == "ready"
    assert note["pageCount"] == 12 and note["sizeBytes"] == 123456
    assert len(note["preview"]) == 300
    assert note["processedAt"] is not None


def test_callback_failed_status(client, store, callback_env, pending_note):
    r = post_signed(client, {"noteId": pending_note, "status": "failed", "error": "not a PDF"})
    assert r.status_code == 200
    assert store.notes[pending_note]["status"] == "failed"


def test_callback_wrong_key_401(client, callback_env, pending_note):
    r = post_signed(client, {"noteId": pending_note, "status": "ready"}, key="other-key")
    assert r.status_code == 401


def test_callback_old_timestamp_401(client, callback_env, pending_note):
    r = post_signed(client, {"noteId": pending_note, "status": "ready"}, ts=str(int(time.time()) - 600))
    assert r.status_code == 401


def test_callback_unknown_note_404(client, callback_env):
    r = post_signed(client, {"noteId": "missing", "status": "ready"})
    assert r.status_code == 404


def test_callback_bad_status_422(client, callback_env, pending_note):
    r = post_signed(client, {"noteId": pending_note, "status": "done"})
    assert r.status_code == 422


def test_callback_without_key_503(client, monkeypatch, pending_note):
    monkeypatch.delenv("CALLBACK_KEY", raising=False)
    r = post_signed(client, {"noteId": pending_note, "status": "ready"})
    assert r.status_code == 503


def test_callback_needs_no_bearer_token(client, callback_env, pending_note):
    # HMAC is the only auth on this endpoint; no Authorization header is sent above.
    r = post_signed(client, {"noteId": pending_note, "status": "ready"})
    assert r.status_code == 200


def test_key_from_env_ignores_bom_and_newline(monkeypatch):
    from app.callback import get_callback_key

    monkeypatch.setenv("CALLBACK_KEY", "\ufeffabc123\r\n")
    assert get_callback_key() == "abc123"
