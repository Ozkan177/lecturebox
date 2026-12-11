from datetime import datetime, timedelta, timezone

from app.main import app
from app.storage import S3Storage, get_storage, object_key


def test_create_note_returns_presigned_post(client, auth_headers):
    r = client.post("/notes", headers=auth_headers, json={"title": "W1", "course": "C", "filename": "w1.pdf"})
    assert r.status_code == 201
    body = r.json()
    assert body["upload"]["url"].startswith("https://")
    assert body["upload"]["fields"]["key"] == f"uploads/{body['note']['id']}.pdf"


def test_create_note_without_storage_503_and_no_orphan(client, auth_headers, store):
    app.dependency_overrides[get_storage] = lambda: None
    r = client.post("/notes", headers=auth_headers, json={"title": "W1", "course": "C", "filename": "w1.pdf"})
    assert r.status_code == 503
    assert store.notes == {}


def test_download_returns_url(client, auth_headers, store, storage):
    store.create_note("n1", {"title": "t", "course": "c", "ownerName": "o", "status": "ready",
                             "filename": "week 1.pdf", "createdAt": datetime.now(timezone.utc)})
    r = client.get("/notes/n1/download", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["url"].startswith("https://")
    assert storage.downloads == [("n1", "week 1.pdf")]


def test_download_unknown_note_404(client, auth_headers):
    r = client.get("/notes/missing/download", headers=auth_headers)
    assert r.status_code == 404


def test_download_requires_auth(client):
    assert client.get("/notes/n1/download").status_code == 401


def test_object_key_matches_contract():
    assert object_key("abc") == "uploads/abc.pdf"


# --------------------------------------------------------------------------- S3Storage with stubbed AWS


class StubSts:
    def __init__(self):
        self.calls = []

    def assume_role_with_web_identity(self, **kw):
        self.calls.append(kw)
        return {"Credentials": {
            "AccessKeyId": "ASIATEST", "SecretAccessKey": "secret", "SessionToken": "token",
            "Expiration": datetime.now(timezone.utc) + timedelta(hours=1),
        }}


def make_storage():
    s = S3Storage("lecturebox-uploads-123", "arn:aws:iam::123:role/lecturebox-gcp-uploader", "eu-north-1",
                  id_token_provider=lambda: "google-id-token")
    s._sts = StubSts()
    return s


def test_presigned_post_conditions_follow_contract():
    s = make_storage()
    post = s.presigned_upload("n1")
    assert post["url"] == "https://lecturebox-uploads-123.s3.eu-north-1.amazonaws.com/"
    f = post["fields"]
    assert f["key"] == "uploads/n1.pdf"
    assert f["Content-Type"] == "application/pdf"
    assert f["x-amz-security-token"] == "token"
    import base64, json
    policy = json.loads(base64.b64decode(f["policy"]))
    assert ["content-length-range", 1, 10 * 1024 * 1024] in policy["conditions"]
    assert {"Content-Type": "application/pdf"} in policy["conditions"]

    call = s._sts.calls[0]
    assert call["RoleArn"].endswith(":role/lecturebox-gcp-uploader")
    assert call["WebIdentityToken"] == "google-id-token"


def test_role_credentials_are_cached():
    s = make_storage()
    s.presigned_upload("a")
    s.presigned_download("a", "a.pdf")
    assert len(s._sts.calls) == 1


def test_presigned_get_is_short_lived_and_sanitizes_filename():
    s = make_storage()
    url = s.presigned_download("n1", 'ders "notu" ğ.pdf')
    assert "uploads/n1.pdf" in url
    assert "X-Amz-Expires=300" in url
    assert "%22notu%22" not in url  # quotes stripped from the filename
