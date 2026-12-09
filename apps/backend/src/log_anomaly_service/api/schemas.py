from typing import Literal

from pydantic import BaseModel


class ServiceInfo(BaseModel):
    name: str
    description: str
    model: str | None


class HealthResponse(BaseModel):
    status: Literal["ok"]
