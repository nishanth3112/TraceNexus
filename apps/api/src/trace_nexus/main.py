import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from trace_nexus.api.errors import install_error_handlers
from trace_nexus.api.routes import alerts, dashboard, health, transactions
from trace_nexus.config import settings
from trace_nexus.services import ingestion


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(ingestion.run_forever()) if settings.ingestion_enabled else None
    yield
    if task is not None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Trace Nexus", lifespan=lifespan)
install_error_handlers(app)
app.include_router(health.router)
app.include_router(transactions.router)
app.include_router(alerts.router)
app.include_router(dashboard.router)
