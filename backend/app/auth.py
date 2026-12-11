"""Entra ID (v2) access token validation."""

from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings

REQUIRED_SCOPE = "access_as_user"


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: str
    name: str


class EntraTokenValidator:
    """Checks signature (JWKS), iss, aud, exp and the access_as_user scope."""

    def __init__(self, tenant_id: str, client_id: str, jwk_client=None):
        self.issuer = f"https://login.microsoftonline.com/{tenant_id}/v2.0"
        self.audience = client_id
        # PyJWKClient caches the key set and re-fetches when it sees an unknown kid.
        self._jwk_client = jwk_client or jwt.PyJWKClient(
            f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys",
            cache_keys=True,
            lifespan=3600,
        )

    def validate(self, token: str) -> dict:
        try:
            signing_key = self._jwk_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise AuthError(str(exc)) from exc

        if REQUIRED_SCOPE not in claims.get("scp", "").split():
            raise AuthError(f"missing scope {REQUIRED_SCOPE}")
        return claims


@lru_cache
def _cached_validator(tenant_id: str, client_id: str) -> EntraTokenValidator:
    return EntraTokenValidator(tenant_id, client_id)


def get_validator() -> EntraTokenValidator | None:
    settings = get_settings()
    if not settings.auth_configured:
        return None
    return _cached_validator(settings.entra_tenant_id, settings.entra_client_id)


_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    validator: EntraTokenValidator | None = Depends(get_validator),
) -> User:
    if validator is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication is not configured")
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Missing bearer token", headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        claims = validator.validate(credentials.credentials)
    except AuthError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Invalid token", headers={"WWW-Authenticate": "Bearer"}
        ) from None

    name = claims.get("name") or claims.get("preferred_username") or "Unknown"
    return User(id=claims.get("oid") or claims.get("sub", ""), name=name)
