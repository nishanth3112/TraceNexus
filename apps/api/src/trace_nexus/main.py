import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from trace_nexus.api.errors import install_error_handlers
from trace_nexus.api.routes import alerts, dashboard, health, transactions
from trace_nexus.config import settings
from trace_nexus.services import ingestion

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("trace_nexus").setLevel(logging.INFO)  # even if a handler exists
logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines carry the Etherscan key


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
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
app.include_router(transactions.router)
app.include_router(alerts.router)
app.include_router(dashboard.router)
