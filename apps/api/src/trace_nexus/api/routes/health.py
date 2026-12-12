from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from trace_nexus.db.session import get_db
from trace_nexus.services.health import database_ok

router = APIRouter()


@router.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
    if database_ok(db):
        return JSONResponse({"status": "ok", "database": "ok"})
    return JSONResponse({"status": "error", "database": "error"}, status_code=503)
