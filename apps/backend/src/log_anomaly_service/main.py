from fastapi import FastAPI

from log_anomaly_service.api.router import router
from log_anomaly_service.db.session import lifespan
from log_anomaly_service.settings import settings

app = FastAPI(
    title=settings.name,
    description=settings.description,
    lifespan=lifespan,
)
app.include_router(router)
