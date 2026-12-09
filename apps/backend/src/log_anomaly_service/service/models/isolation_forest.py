import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Self

from log_anomaly_service.service.errors import InvalidLogsError
from log_anomaly_service.service.models.base import AnomalyModel
from log_anomaly_service.service.result import ModelResult


class LogModel(Protocol):
    def predict(self, logs: list[str]) -> tuple[bool, float]: ...


@dataclass(frozen=True)
class IsolationForestPredictor(AnomalyModel):
    name = "isolation_forest"
    model: LogModel

    @classmethod
    def load_model(cls, path: Path | None = None) -> Self:
        if path is None:
            from log_anomaly_service.settings import settings

            path = settings.isolation_forest_path
        with path.open("rb") as file:
            model = pickle.load(file)
        if not callable(getattr(model, "predict", None)):
            raise ValueError(f"У модели из файла «{path}» нет метода predict(logs).")
        return cls(model)

    def predict(self, logs: list[str]) -> ModelResult:
        try:
            is_anomaly, score = self.model.predict(logs)
        except ValueError as error:
            raise InvalidLogsError(str(error)) from error
        return ModelResult(model=self.name, is_anomaly=is_anomaly, score=score)


load_model = IsolationForestPredictor.load_model
