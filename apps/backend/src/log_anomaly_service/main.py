from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from fastapi import FastAPI

from log_anomaly_service.api.errors import register_error_handlers
from log_anomaly_service.api.router import router
from log_anomaly_service.db.session import lifespan as database_lifespan
from log_anomaly_service.service.analyzer import analyzer
from log_anomaly_service.settings import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[Mapping[str, object]]:
    analyzer.initialize()
    async with database_lifespan(app) as state:
        yield state


app = FastAPI(
    title=settings.name,
    description=settings.description,
    lifespan=lifespan,
)
app.include_router(router)
register_error_handlers(app)
