from fastapi import APIRouter

from log_anomaly_service.api.schemas import ForwardRequest, HealthResponse, ServiceInfo
from log_anomaly_service.service.analyzer import analyzer
from log_anomaly_service.service.models.isolation_forest import IsolationForestPredictor
from log_anomaly_service.service.predictions import predict
from log_anomaly_service.service.result import AnalysisResult, ModelResult
from log_anomaly_service.settings import settings

router = APIRouter()


@router.get("/info")
def info() -> ServiceInfo:
    return ServiceInfo(
        name=settings.name,
        description=settings.description,
        models=analyzer.get_model_names(),
    )


@router.get("/models")
def list_models() -> list[str]:
    return analyzer.get_model_names()


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.post("/forward")
def forward(request: ForwardRequest) -> AnalysisResult:
    return predict(request.logs)


@router.post("/predict/isolation_forest")
def predict_isolation_forest(request: ForwardRequest) -> ModelResult:
    result = predict(request.logs, model_name=IsolationForestPredictor.name)
    return result.model_results[0]
