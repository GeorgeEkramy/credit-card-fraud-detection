"""Password hashing (Argon2id) and tokens (short-lived JWT + opaque refresh token)."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from ..domain.entities import Principal, Role, User
from .errors import AuthenticationError

_ALGORITHM = "HS256"  # pinned: never taken from the token header
_ISSUER, _AUDIENCE = "fraud-api", "fraud-console"


class Argon2Hasher:
    def __init__(self):
        self._hasher = PasswordHasher()
        # Verified when the user does not exist, so timing does not reveal usernames.
        self._decoy = self._hasher.hash(secrets.token_urlsafe(16))

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str | None, password: str) -> bool:
        try:
            self._hasher.verify(password_hash or self._decoy, password)
        except (Argon2Error, InvalidHashError):
            return False
        return password_hash is not None


class TokenService:
    def __init__(self, secret: str, access_minutes: int):
        self._secret = secret
        self.access_lifetime = timedelta(minutes=access_minutes)

    def issue(self, user: User) -> str:
        now = datetime.now(UTC)
        claims = {
            "sub": str(user.id),
            "name": user.username,
            "role": user.role.value,
            "iat": now,
            "exp": now + self.access_lifetime,
            "jti": secrets.token_urlsafe(8),
            "iss": _ISSUER,
            "aud": _AUDIENCE,
        }
        return jwt.encode(claims, self._secret, algorithm=_ALGORITHM)

    def verify(self, token: str) -> Principal:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[_ALGORITHM],
                audience=_AUDIENCE,
                issuer=_ISSUER,
                options={"require": ["exp", "iat", "sub", "role", "name"]},
            )
            return Principal(int(claims["sub"]), claims["name"], Role(claims["role"]))
        except (jwt.PyJWTError, ValueError) as error:
            raise AuthenticationError("Your session has ended. Please sign in again.") from error


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    """Refresh tokens are stored hashed: a database leak does not leak sessions."""
    return hashlib.sha256(token.encode()).hexdigest()
