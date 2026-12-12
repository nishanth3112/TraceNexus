"""Demo sign-in (docs/api_contracts.md section 4.3) with HMAC-signed tokens.

A token is base64url(JSON payload) + "." + base64url(HMAC-SHA256 of that payload, keyed with
APP_SECRET). It is opaque to the frontend.
"""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from trace_nexus.api.errors import InvalidCredentialsError, UnauthorizedError
from trace_nexus.config import settings
from trace_nexus.schemas.api import LoginResponse
from trace_nexus.schemas.enums import Role

TOKEN_TTL = timedelta(hours=24)


class User(BaseModel):
    username: str
    role: Role


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(payload: str) -> str:
    if not settings.app_secret:  # an empty key would let anyone forge tokens
        raise RuntimeError("APP_SECRET is not set")
    return _b64(hmac.new(settings.app_secret.encode(), payload.encode(), hashlib.sha256).digest())


def issue_token(username: str, role: Role, now: datetime | None = None) -> tuple[str, datetime]:
    expires = (now or datetime.now(UTC)).replace(microsecond=0) + TOKEN_TTL
    payload = _b64(
        json.dumps({"sub": username, "role": role, "exp": int(expires.timestamp())}).encode()
    )
    return f"{payload}.{_signature(payload)}", expires


def verify_token(token: str) -> User:
    payload, _, signature = token.partition(".")
    # Bytes, not str: compare_digest raises on non-ASCII text, which a caller controls.
    if not hmac.compare_digest(signature.encode(), _signature(payload).encode()):
        raise UnauthorizedError("Invalid token")
    try:
        claims = json.loads(_unb64(payload))
        user = User(username=claims["sub"], role=claims["role"])
        expired = claims["exp"] <= datetime.now(UTC).timestamp()
    except (ValueError, KeyError, TypeError) as exc:
        raise UnauthorizedError("Invalid token") from exc
    if expired:
        raise UnauthorizedError("Token expired")
    return user


def login(username: str, password: str) -> LoginResponse:
    # The demo users are named after their roles.
    passwords = {"analyst": settings.demo_analyst_password, "viewer": settings.demo_viewer_password}
    expected = passwords.get(username, "")
    if not expected or not hmac.compare_digest(password.encode(), expected.encode()):
        raise InvalidCredentialsError("Wrong username or password")
    token, expires = issue_token(username, Role(username))
    return LoginResponse(
        access_token=token, username=username, role=Role(username), expires_at=expires
    )
