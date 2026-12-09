from typing import Literal

from pydantic import BaseModel, Field


class ServiceInfo(BaseModel):
    name: str
    description: str
    models: list[str]


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ForwardRequest(BaseModel):
    logs: list[str] = Field(min_length=1)
