from abc import ABC, abstractmethod
from typing import Self

from log_anomaly_service.service.result import ModelResult


class AnomalyModel(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @classmethod
    @abstractmethod
    def load_model(cls) -> Self: ...

    @abstractmethod
    def predict(self, logs: list[str]) -> ModelResult: ...
