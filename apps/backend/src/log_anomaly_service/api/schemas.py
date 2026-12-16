from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from log_anomaly_service.service.result import ModelResult


class ServiceInfo(BaseModel):
    name: str
    description: str
    models: list[str]


class HealthResponse(BaseModel):
    status: Literal['ok']


class ForwardRequest(BaseModel):
    logs: list[str] = Field(min_length=1, description='Строки лога одной сессии HDFS')


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal['bearer'] = 'bearer'
    expires_in: int


class HistoryEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    requested_at: datetime
    duration_ms: float
    is_anomaly: bool | None
    model_results: list[ModelResult]


class HistoryPage(BaseModel):
    items: list[HistoryEntry]
    limit: int
    offset: int
    has_more: bool


class ErrorResponse(BaseModel):
    detail: str
