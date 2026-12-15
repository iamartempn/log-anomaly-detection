from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from log_anomaly_service.api.errors import register_error_handlers
from log_anomaly_service.api.router import router
from log_anomaly_service.db.session import database_lifespan
from log_anomaly_service.service.analyzer import analyzer
from log_anomaly_service.settings import settings


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    analyzer.initialize()
    with database_lifespan():
        yield


app = FastAPI(
    title=settings.name,
    description=settings.description,
    lifespan=lifespan,
)
app.include_router(router)
register_error_handlers(app)

if settings.frontend_path is not None:
    app.mount(
        '/ui', StaticFiles(directory=settings.frontend_path, html=True), name='ui'
    )
