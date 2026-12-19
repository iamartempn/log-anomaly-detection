from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from log_anomaly_service.api.auth import issue_token, require_admin
from log_anomaly_service.api.schemas import (
    ErrorResponse,
    ForwardRequest,
    HealthResponse,
    HistoryEntry,
    HistoryPage,
    ServiceInfo,
    StatsResponse,
    TokenResponse,
)
from log_anomaly_service.db.session import get_session
from log_anomaly_service.service.analyzer import analyzer
from log_anomaly_service.service.history import clear_history, list_history
from log_anomaly_service.service.models.isolation_forest import IsolationForestPredictor
from log_anomaly_service.service.predictions import predict
from log_anomaly_service.service.result import AnalysisResult, ModelResult
from log_anomaly_service.service.stats import get_prediction_stats
from log_anomaly_service.settings import settings

router = APIRouter()
DatabaseSession = Annotated[Session, Depends(get_session)]


@router.get('/info')
def info() -> ServiceInfo:
    return ServiceInfo(
        name=settings.name,
        description=settings.description,
        models=analyzer.get_model_names(),
    )


@router.get('/models')
def list_models() -> list[str]:
    return analyzer.get_model_names()


@router.get('/health')
def health() -> HealthResponse:
    return HealthResponse(status='ok')


@router.post('/forward')
def forward(request: ForwardRequest, session: DatabaseSession) -> AnalysisResult:
    return predict(request.logs, session)


@router.post('/predict/isolation_forest')
def predict_isolation_forest(
    request: ForwardRequest, session: DatabaseSession
) -> ModelResult:
    result = predict(request.logs, session, model_name=IsolationForestPredictor.name)
    return result.model_results[0]


@router.get('/history', summary='Получить историю предсказаний')
def history(
    session: DatabaseSession,
    is_anomaly: Annotated[
        bool | None, Query(description='Фильтр по итоговому решению')
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> HistoryPage:
    rows = list_history(session, limit=limit + 1, offset=offset, is_anomaly=is_anomaly)
    return HistoryPage(
        items=[HistoryEntry.model_validate(row) for row in rows[:limit]],
        limit=limit,
        offset=offset,
        has_more=len(rows) > limit,
    )


@router.get('/stats', summary='Получить статистику вызовов предсказания')
def stats(session: DatabaseSession) -> StatsResponse:
    return StatsResponse.model_validate(get_prediction_stats(session))


@router.post(
    '/token',
    summary='Получить токен администратора по логину и паролю',
    responses={401: {'model': ErrorResponse, 'description': 'Неверные учетные данные'}},
)
def token(
    response: Response,
    credentials: Annotated[TokenResponse, Depends(issue_token)],
) -> TokenResponse:
    response.headers['Cache-Control'] = 'no-store'
    return credentials


@router.delete(
    '/history',
    summary='Удалить историю предсказаний',
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
    responses={401: {'model': ErrorResponse, 'description': 'Нет действующего токена'}},
)
def delete_history(session: DatabaseSession) -> Response:
    clear_history(session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
