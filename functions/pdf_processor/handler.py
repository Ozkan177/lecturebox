"""LectureBox PDF processor (AWS Lambda, triggered by S3 ObjectCreated on uploads/*.pdf).

For every uploaded PDF it reads the page count, the size and a short text preview of the first page,
stores the result as processed/{noteId}.json in the same bucket and reports it to the API on
Google Cloud Run with an HMAC-SHA256 signed POST /internal/processed.
"""

import hashlib
import hmac
import io
import json
import logging
import os
import re
import time
import urllib.request
from urllib.parse import unquote_plus

log = logging.getLogger()
log.setLevel(logging.INFO)

UPLOAD_KEY = re.compile(r"^uploads/([A-Za-z0-9_-]{1,64})\.pdf$")
PREVIEW_CHARS = 300
KEY_TTL_SECONDS = 300  # re-read the callback key every 5 minutes, so a rotation needs no redeploy
HTTP_TIMEOUT_SECONDS = 20  # Cloud Run scales to zero; a cold start takes several seconds

_clients = {}
_key_cache = {"value": None, "loaded_at": 0.0}


def _client(name):
    if name not in _clients:
        import boto3  # provided by the Lambda runtime; imported lazily so unit tests do not need it

        _clients[name] = boto3.client(name)
    return _clients[name]


def note_id_from_key(key):
    match = UPLOAD_KEY.match(key)
    return match.group(1) if match else None


def callback_key(now=None):
    now = time.time() if now is None else now
    if _key_cache["value"] is None or now - _key_cache["loaded_at"] > KEY_TTL_SECONDS:
        secret = _client("secretsmanager").get_secret_value(SecretId=os.environ["CALLBACK_SECRET_ID"])
        _key_cache["value"] = secret["SecretString"].strip().lstrip("\ufeff")  # tolerate a BOM
        _key_cache["loaded_at"] = now
    return _key_cache["value"]


def sign(key, timestamp, body):
    """hex(HMAC_SHA256(key, "<timestamp>.<raw body>")), the same scheme as backend/app/callback.py."""
    message = timestamp.encode() + b"." + body
    return hmac.new(key.encode(), message, hashlib.sha256).hexdigest()


def analyse_pdf(data):
    """Returns (page_count, preview). Raises if the bytes are not a readable PDF."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    page_count = len(reader.pages)
    text = ""
    if page_count:
        text = reader.pages[0].extract_text() or ""
    preview = " ".join(text.split())[:PREVIEW_CHARS]
    return page_count, preview


def build_result(note_id, data):
    result = {
        "noteId": note_id,
        "status": "ready",
        "pageCount": 0,
        "sizeBytes": len(data),
        "preview": "",
        "error": None,
    }
    try:
        result["pageCount"], result["preview"] = analyse_pdf(data)
    except Exception as exc:  # a broken upload is reported as failed instead of retried forever
        log.warning("could not read %s: %s", note_id, exc)
        result["status"] = "failed"
        result["error"] = f"Could not read the PDF: {exc}"[:PREVIEW_CHARS]
    return result


def post_callback(body):
    url = os.environ["API_URL"].rstrip("/") + "/internal/processed"
    timestamp = str(int(time.time()))
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Timestamp": timestamp,
            "X-Signature": sign(callback_key(), timestamp, body),
        },
    )
    # A non-2xx answer raises HTTPError, so the asynchronous S3 invocation is retried.
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        return response.status


def process(bucket, key):
    note_id = note_id_from_key(key)
    if note_id is None:
        log.info("ignoring object %s", key)
        return None

    data = _client("s3").get_object(Bucket=bucket, Key=key)["Body"].read()
    result = build_result(note_id, data)
    body = json.dumps(result, separators=(",", ":")).encode()

    _client("s3").put_object(
        Bucket=bucket, Key=f"processed/{note_id}.json", Body=body, ContentType="application/json"
    )
    status = post_callback(body)
    log.info(
        "note %s: %s, %s pages, %s bytes, callback HTTP %s",
        note_id, result["status"], result["pageCount"], result["sizeBytes"], status,
    )
    return result


def handler(event, context):
    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])  # S3 event keys are URL-encoded
        results.append(process(bucket, key))
    return {"processed": [r["noteId"] for r in results if r]}
