from typing import Self

from log_anomaly_service.service.models.base import AnomalyModel
from log_anomaly_service.service.result import ModelResult


class StubModel(AnomalyModel):
    @classmethod
    def load_model(cls) -> Self:
        return cls()

    def predict(self, logs: list[str]) -> ModelResult:
        return ModelResult(model=self.name)
