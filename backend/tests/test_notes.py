from datetime import datetime, timedelta, timezone

NOTE_KEYS = {
    "id", "title", "course", "ownerName", "status", "sizeBytes",
    "pageCount", "preview", "createdAt", "processedAt",
}


def test_health_needs_no_auth(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_list_notes_empty(client, auth_headers):
    r = client.get("/notes", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == {"notes": []}


def test_create_note_matches_contract(client, auth_headers, store):
    r = client.post(
        "/notes",
        headers=auth_headers,
        json={"title": "Week 3", "course": "CSE 101", "filename": "week3.PDF"},
    )
    assert r.status_code == 201
    body = r.json()
    note = body["note"]
    assert set(note) == NOTE_KEYS
    assert note["status"] == "pending"
    assert note["ownerName"] == "Test Student"
    assert note["sizeBytes"] == 0 and note["pageCount"] == 0 and note["preview"] == ""
    assert note["processedAt"] is None
    assert note["createdAt"].endswith("Z")
    assert set(body["upload"]) == {"url", "fields"}
    assert note["id"] in store.notes
    assert store.notes[note["id"]]["ownerId"] == "user-oid-1"


def test_list_notes_newest_first(client, auth_headers, store):
    now = datetime.now(timezone.utc)
    base = {"course": "C", "ownerName": "A", "status": "ready", "processedAt": None}
    store.create_note("old", {**base, "title": "old", "createdAt": now - timedelta(days=1)})
    store.create_note("new", {**base, "title": "new", "createdAt": now})

    r = client.get("/notes", headers=auth_headers)
    notes = r.json()["notes"]
    assert [n["id"] for n in notes] == ["new", "old"]
    assert all(set(n) == NOTE_KEYS for n in notes)


def test_create_note_rejects_non_pdf(client, auth_headers):
    r = client.post("/notes", headers=auth_headers, json={"title": "x", "course": "y", "filename": "a.docx"})
    assert r.status_code == 422


def test_create_note_rejects_missing_title(client, auth_headers):
    r = client.post("/notes", headers=auth_headers, json={"course": "y", "filename": "a.pdf"})
    assert r.status_code == 422


def test_create_note_requires_auth(client):
    r = client.post("/notes", json={"title": "x", "course": "y", "filename": "a.pdf"})
    assert r.status_code == 401


def test_cors_preflight_allows_localhost(client):
    r = client.options(
        "/notes",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
