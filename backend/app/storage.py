"""S3 presigned URLs, signed with short-lived AWS credentials obtained without any AWS key.

Cloud Run's service account gets a Google ID token (audience "lecturebox-aws") from the metadata
server and exchanges it with sts:AssumeRoleWithWebIdentity for the lecturebox-gcp-uploader role.
"""

import threading
import urllib.request
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Protocol

from .config import get_settings

TOKEN_AUDIENCE = "lecturebox-aws"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
URL_TTL_SECONDS = 300
METADATA_IDENTITY_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity"
    f"?audience={TOKEN_AUDIENCE}&format=full"
)


def object_key(note_id: str) -> str:
    return f"uploads/{note_id}.pdf"


class Storage(Protocol):
    def presigned_upload(self, note_id: str) -> dict: ...
    def presigned_download(self, note_id: str, filename: str) -> str: ...


def fetch_google_id_token() -> str:
    req = urllib.request.Request(METADATA_IDENTITY_URL, headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.read().decode()


class S3Storage:
    def __init__(self, bucket: str, role_arn: str, region: str, id_token_provider=fetch_google_id_token):
        import boto3
        from botocore import UNSIGNED
        from botocore.config import Config

        self._boto3 = boto3
        self._config = Config
        self.bucket = bucket
        self.role_arn = role_arn
        self.region = region
        self._id_token_provider = id_token_provider
        # AssumeRoleWithWebIdentity is not signed, so no AWS credentials are needed for this call.
        self._sts = boto3.client(
            "sts",
            region_name=region,
            endpoint_url=f"https://sts.{region}.amazonaws.com",
            config=Config(signature_version=UNSIGNED),
        )
        self._lock = threading.Lock()
        self._s3 = None
        self._expires_at = datetime.min.replace(tzinfo=timezone.utc)

    def _client(self):
        """S3 client with role credentials, refreshed 5 minutes before they expire."""
        with self._lock:
            if self._s3 is None or datetime.now(timezone.utc) >= self._expires_at - timedelta(minutes=5):
                creds = self._sts.assume_role_with_web_identity(
                    RoleArn=self.role_arn,
                    RoleSessionName="lecturebox-api",
                    WebIdentityToken=self._id_token_provider(),
                    DurationSeconds=3600,
                )["Credentials"]
                self._s3 = self._boto3.client(
                    "s3",
                    region_name=self.region,
                    endpoint_url=f"https://s3.{self.region}.amazonaws.com",
                    aws_access_key_id=creds["AccessKeyId"],
                    aws_secret_access_key=creds["SecretAccessKey"],
                    aws_session_token=creds["SessionToken"],
                    config=self._config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
                )
                self._expires_at = creds["Expiration"]
            return self._s3

    def presigned_upload(self, note_id: str) -> dict:
        post = self._client().generate_presigned_post(
            Bucket=self.bucket,
            Key=object_key(note_id),
            Fields={"Content-Type": "application/pdf"},
            Conditions=[
                {"Content-Type": "application/pdf"},
                ["content-length-range", 1, MAX_UPLOAD_BYTES],
            ],
            ExpiresIn=URL_TTL_SECONDS,
        )
        return {"url": post["url"], "fields": post["fields"]}

    def presigned_download(self, note_id: str, filename: str) -> str:
        safe = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in filename) or "note.pdf"
        return self._client().generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": object_key(note_id),
                "ResponseContentDisposition": f'attachment; filename="{safe}"',
                "ResponseContentType": "application/pdf",
            },
            ExpiresIn=URL_TTL_SECONDS,
        )


@lru_cache
def _cached_storage(bucket: str, role_arn: str, region: str) -> S3Storage:
    return S3Storage(bucket, role_arn, region)


def get_storage() -> Storage | None:
    s = get_settings()
    if not (s.uploads_bucket and s.aws_role_arn):
        return None
    return _cached_storage(s.uploads_bucket, s.aws_role_arn, s.aws_region)
