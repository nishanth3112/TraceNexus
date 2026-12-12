import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from trace_nexus.api.deps import current_user
from trace_nexus.api.errors import install_error_handlers
from trace_nexus.api.routes import (
    addresses,
    alerts,
    auth,
    dashboard,
    health,
    intelligence,
    investigations,
    transactions,
)
from trace_nexus.config import settings
from trace_nexus.services import ingestion
from trace_nexus.services import investigations as investigation_runs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("trace_nexus").setLevel(logging.INFO)  # even if a handler exists
logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines carry the Etherscan key


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Each deploy restarts the container, so no run survives it (contract 4.4). The API still
    # starts without a database, like /health, which then reports it.
    try:
        investigation_runs.mark_interrupted()
    except SQLAlchemyError:
        logging.getLogger(__name__).exception("Could not mark interrupted investigations")
    task = asyncio.create_task(ingestion.run_forever()) if settings.ingestion_enabled else None
    yield
    if task is not None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Trace Nexus", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
install_error_handlers(app)
app.include_router(health.router)
app.include_router(auth.router)
for router in (
    addresses.router,
    transactions.router,
    alerts.router,
    dashboard.router,
    investigations.router,
    intelligence.router,
):
    app.include_router(router, dependencies=[Depends(current_user)])
