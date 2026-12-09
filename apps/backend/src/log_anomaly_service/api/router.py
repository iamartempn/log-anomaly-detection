from fastapi import APIRouter

from log_anomaly_service.api.schemas import HealthResponse, ServiceInfo
from log_anomaly_service.settings import settings

router = APIRouter()


@router.get("/info")
def info() -> ServiceInfo:
    return ServiceInfo(name=settings.name, description=settings.description, model=None)


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")
