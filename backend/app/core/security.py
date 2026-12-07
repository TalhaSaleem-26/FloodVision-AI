from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from argon2.low_level import Type

from app.core.errors import ApplicationError
from app.database.config import PersistenceSettings

ALGORITHM = "HS256"
REQUIRED_CLAIMS = ("iss", "aud", "exp", "iat", "sub", "sid", "jti", "typ")


class InvalidCredentials(ApplicationError):
    status = 401
    code = "invalid_credentials"
    public_message = "Authentication failed."
    headers = {"WWW-Authenticate": "Bearer"}


class Security:
    def __init__(self, settings: PersistenceSettings):
        self.settings = settings
        self.key = settings.auth_signing_key.get_secret_value()
        self.passwords = PasswordHasher(
            time_cost=2, memory_cost=19456, parallelism=1, hash_len=32, salt_len=16, type=Type.ID,
        )
        self.dummy_hash = self.passwords.hash("dummy password for absent accounts")

    def verify_password(self, stored_hash: str, password: str) -> bool:
        try:
            return self.passwords.verify(stored_hash, password)
        except (VerificationError, InvalidHashError):
            return False

    def issue_access(self, user_id: UUID, family_id: UUID) -> str:
        now = datetime.now(UTC)
        return jwt.encode({
            "iss": self.settings.auth_issuer, "aud": self.settings.auth_audience,
            "exp": now + timedelta(seconds=self.settings.auth_access_seconds),
            "iat": now, "sub": str(user_id), "sid": str(family_id),
            "jti": str(uuid4()), "typ": "access",
        }, self.key, algorithm=ALGORITHM)

    def verify_access(self, token: str) -> tuple[UUID, UUID]:
        if len(token) > 4096:
            raise InvalidCredentials()
        try:
            claims = jwt.decode(
                token, self.key, algorithms=[ALGORITHM],
                issuer=self.settings.auth_issuer, audience=self.settings.auth_audience,
                options={"require": list(REQUIRED_CLAIMS), "strict_aud": True},
            )
            if claims["typ"] != "access":
                raise ValueError("Unexpected token type")
            UUID(claims["jti"])
            return UUID(claims["sub"]), UUID(claims["sid"])
        except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError, OverflowError):
            raise InvalidCredentials() from None
