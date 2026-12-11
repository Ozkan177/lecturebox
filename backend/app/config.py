import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    gcp_project_id: str
    entra_tenant_id: str
    entra_client_id: str
    cors_origins: list[str]
    aws_region: str
    aws_role_arn: str
    uploads_bucket: str

    @property
    def auth_configured(self) -> bool:
        return bool(self.entra_tenant_id and self.entra_client_id)


@lru_cache
def get_settings() -> Settings:
    origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173")
    return Settings(
        gcp_project_id=os.environ.get("GCP_PROJECT_ID", ""),
        entra_tenant_id=os.environ.get("ENTRA_TENANT_ID", ""),
        entra_client_id=os.environ.get("ENTRA_CLIENT_ID", ""),
        cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
        aws_region=os.environ.get("AWS_REGION", "eu-central-1"),
        aws_role_arn=os.environ.get("AWS_ROLE_ARN", ""),
        uploads_bucket=os.environ.get("UPLOADS_BUCKET", ""),
    )
