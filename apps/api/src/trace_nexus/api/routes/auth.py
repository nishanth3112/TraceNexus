from fastapi import APIRouter

from trace_nexus.schemas.api import LoginRequest, LoginResponse
from trace_nexus.services import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest) -> LoginResponse:
    return auth.login(body.username, body.password)
