from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import InvalidCredentials, Security
from app.database.config import PersistenceSettings

KEY = "a synthetic test signing key with at least 32 bytes"


@pytest.fixture
def security():
    return Security(PersistenceSettings(auth_signing_key=KEY))


def test_password_hash_parameters_and_verification(security):
    password = "A Synthetic Password 123!"
    hashed = security.passwords.hash(password)
    assert hashed.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert security.verify_password(hashed, password)
    assert not security.verify_password(hashed, "wrong")
    assert not security.verify_password("malformed", password)


@pytest.mark.parametrize("case", [
    "signature", "algorithm", "issuer", "audience", "expiry", "missing", "type",
    "subject", "session", "oversized",
])
def test_invalid_jwt_claims(security, case):
    token = security.issue_access(uuid4(), uuid4())
    claims = jwt.decode(token, options={"verify_signature": False})
    key, algorithm = KEY, "HS256"
    if case == "signature":
        key = "different synthetic test signing key with 32 bytes"
    elif case == "algorithm":
        algorithm, key = "HS384", KEY * 2
    elif case == "issuer":
        claims["iss"] = "other"
    elif case == "audience":
        claims["aud"] = "other"
    elif case == "expiry":
        claims["exp"] = datetime.now(UTC) - timedelta(seconds=1)
    elif case == "missing":
        del claims["sid"]
    elif case == "type":
        claims["typ"] = "refresh"
    elif case == "subject":
        claims["sub"] = "invalid"
    elif case == "session":
        claims["sid"] = "invalid"
    token = jwt.encode(claims, key, algorithm=algorithm)
    if case == "oversized":
        token = "x" * 4097
    with pytest.raises(InvalidCredentials):
        security.verify_access(token)


@pytest.mark.parametrize("url", ["invalid", "sqlite:///db", "postgresql+psycopg://localhost/db?sslmode=disable"])
def test_bad_database_config_is_sanitized(url):
    with pytest.raises(ValidationError) as exc:
        PersistenceSettings(database_url=url)
    assert url not in str(exc.value)


def test_config_requires_key_and_secure_production_origin():
    url = "postgresql+psycopg://localhost/example"
    with pytest.raises(ValidationError):
        PersistenceSettings(auth_signing_key="short")
    with pytest.raises(ValueError, match="signing key"):
        PersistenceSettings(database_url=url).validate_api(Settings())
    with pytest.raises(ValueError, match="HTTPS"):
        PersistenceSettings(database_url=url, auth_signing_key=KEY).validate_api(Settings(environment="production"))
    with pytest.raises(ValueError, match="local HTTP"):
        PersistenceSettings(auth_origin="http://example.com", auth_cookie_secure=False).validate_api(Settings())
    PersistenceSettings(
        database_url=url, auth_signing_key=KEY, auth_origin="https://api.example.com",
    ).validate_api(Settings(environment="production"))
