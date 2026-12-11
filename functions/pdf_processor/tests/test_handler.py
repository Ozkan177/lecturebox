import io
import json

import pytest

import handler

# Shared test vector with backend/tests/test_callback.py: both sides must sign the same bytes.
VECTOR_KEY = "lecturebox-test-key"
VECTOR_TS = "1765000000"
VECTOR_BODY = (
    b'{"noteId":"abc123","status":"ready","pageCount":12,"sizeBytes":123456,"preview":"Hello","error":null}'
)
VECTOR_SIG = "86309e509e1673409f00f0737463e9d59b4ee7fce35deb5bffacd5466aac6cc0"


def make_pdf(*page_texts):
    """Builds a small valid PDF with one Helvetica text line per page."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in page_texts:
        stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        content_ref = len(objects)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents {content_ref} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1"))
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


class FakeBody:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data


class FakeS3:
    def __init__(self, objects):
        self.objects = dict(objects)

    def get_object(self, Bucket, Key):
        return {"Body": FakeBody(self.objects[Key])}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body


class FakeSecrets:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def get_secret_value(self, SecretId):
        self.calls += 1
        return {"SecretString": self.value}


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv("API_URL", "https://api.example.test/")
    monkeypatch.setenv("CALLBACK_SECRET_ID", "lecturebox/callback-key")
    handler._clients.clear()
    handler._key_cache.update(value=None, loaded_at=0.0)
    yield
    handler._clients.clear()


def test_sign_matches_shared_vector():
    assert handler.sign(VECTOR_KEY, VECTOR_TS, VECTOR_BODY) == VECTOR_SIG


@pytest.mark.parametrize(
    "key, expected",
    [
        ("uploads/0123abcd.pdf", "0123abcd"),
        ("uploads/abc_DEF-9.pdf", "abc_DEF-9"),
        ("processed/0123abcd.json", None),
        ("uploads/nested/x.pdf", None),
        ("uploads/x.txt", None),
    ],
)
def test_note_id_from_key(key, expected):
    assert handler.note_id_from_key(key) == expected


def test_build_result_reads_pages_and_preview():
    data = make_pdf("Linear algebra week 3", "Second page")
    result = handler.build_result("n1", data)
    assert result["status"] == "ready"
    assert result["pageCount"] == 2
    assert result["sizeBytes"] == len(data)
    assert "Linear algebra week 3" in result["preview"]
    assert result["error"] is None


def test_build_result_limits_preview_length():
    result = handler.build_result("n1", make_pdf("x" * 1000))
    assert len(result["preview"]) == handler.PREVIEW_CHARS


def test_build_result_marks_broken_pdf_as_failed():
    result = handler.build_result("n1", b"this is not a pdf")
    assert result["status"] == "failed"
    assert result["pageCount"] == 0
    assert result["error"].startswith("Could not read the PDF")


def test_callback_key_is_cached_and_refreshed(monkeypatch):
    secrets = FakeSecrets(" key-1\n")
    handler._clients["secretsmanager"] = secrets
    assert handler.callback_key(now=1000) == "key-1"
    assert handler.callback_key(now=1000 + handler.KEY_TTL_SECONDS) == "key-1"
    assert secrets.calls == 1

    secrets.value = "key-2"  # rotated
    assert handler.callback_key(now=1001 + handler.KEY_TTL_SECONDS) == "key-2"
    assert secrets.calls == 2


def test_handler_writes_result_and_posts_signed_callback(monkeypatch):
    pdf = make_pdf("Operating systems")
    s3 = FakeS3({"uploads/note42.pdf": pdf})
    handler._clients["s3"] = s3
    handler._clients["secretsmanager"] = FakeSecrets(VECTOR_KEY)

    sent = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout):
        sent["url"] = request.full_url
        sent["headers"] = dict(request.header_items())
        sent["body"] = request.data
        return FakeResponse()

    monkeypatch.setattr(handler.urllib.request, "urlopen", fake_urlopen)

    event = {"Records": [{"s3": {"bucket": {"name": "b"}, "object": {"key": "uploads/note42.pdf"}}}]}
    assert handler.handler(event, None) == {"processed": ["note42"]}

    stored = s3.objects["processed/note42.json"]
    assert sent["body"] == stored  # the same bytes are stored and signed
    assert sent["url"] == "https://api.example.test/internal/processed"
    assert json.loads(stored)["pageCount"] == 1
    ts = sent["headers"]["X-timestamp"]
    assert sent["headers"]["X-signature"] == handler.sign(VECTOR_KEY, ts, stored)


def test_handler_ignores_other_keys():
    handler._clients["s3"] = FakeS3({})
    event = {"Records": [{"s3": {"bucket": {"name": "b"}, "object": {"key": "processed/x.json"}}}]}
    assert handler.handler(event, None) == {"processed": []}
