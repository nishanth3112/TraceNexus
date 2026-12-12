from fastapi import FastAPI

from trace_nexus.api.errors import install_error_handlers
from trace_nexus.api.routes import health

app = FastAPI(title="Trace Nexus")
install_error_handlers(app)
app.include_router(health.router)
