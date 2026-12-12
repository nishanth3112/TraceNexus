"""Auth dependencies: every /api route needs a signed-in user; every POST needs an analyst."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from trace_nexus.api.errors import ForbiddenError, UnauthorizedError
from trace_nexus.schemas.enums import Role
from trace_nexus.services import auth
from trace_nexus.services.auth import User

_bearer = HTTPBearer(auto_error=False)  # so a missing token gets the contract's error body


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise UnauthorizedError("Sign in first")
    return auth.verify_token(credentials.credentials)


def analyst(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != Role.ANALYST:
        raise ForbiddenError("Only an analyst can do this")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
Analyst = Annotated[User, Depends(analyst)]
