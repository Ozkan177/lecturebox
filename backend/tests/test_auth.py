import time

import pytest

from app.auth import AuthError, get_validator
from app.main import app
from tests.conftest import CLIENT_ID


def test_valid_token_returns_claims(validator, make_token):
    claims = validator.validate(make_token())
    assert claims["aud"] == CLIENT_ID
    assert claims["name"] == "Test Student"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "api://someone-else"},
        {"iss": "https://login.microsoftonline.com/other-tenant/v2.0"},
        {"exp": int(time.time()) - 60},
        {"scp": "User.Read"},
        {"scp": None},
        {"exp": None},
    ],
    ids=["wrong-aud", "wrong-iss", "expired", "wrong-scope", "no-scope", "no-exp"],
)
def test_invalid_claims_are_rejected(validator, make_token, overrides):
    with pytest.raises(AuthError):
        validator.validate(make_token(**overrides))


def test_token_signed_with_other_key_is_rejected(validator, make_token, other_rsa_key):
    with pytest.raises(AuthError):
        validator.validate(make_token(key=other_rsa_key))


def test_garbage_token_is_rejected(validator):
    with pytest.raises(AuthError):
        validator.validate("not-a-jwt")


def test_missing_token_returns_401(client):
    r = client.get("/notes")
    assert r.status_code == 401


def test_invalid_token_returns_401(client, make_token):
    r = client.get("/notes", headers={"Authorization": f"Bearer {make_token(aud='wrong')}"})
    assert r.status_code == 401


def test_auth_not_configured_returns_503(client, auth_headers):
    app.dependency_overrides[get_validator] = lambda: None
    r = client.get("/notes", headers=auth_headers)
    assert r.status_code == 503
