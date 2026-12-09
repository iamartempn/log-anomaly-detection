from log_anomaly_service.service.models.base import AnomalyModel
from log_anomaly_service.service.models.isolation_forest import IsolationForestPredictor
from log_anomaly_service.service.models.model_2 import Model2
from log_anomaly_service.service.models.model_3 import Model3
from log_anomaly_service.service.models.model_4 import Model4
from log_anomaly_service.service.result import AnalysisResult, ModelResult


class Analyzer:
    _MODEL_CLASSES: tuple[type[AnomalyModel], ...] = (
        IsolationForestPredictor,
        Model2,
        Model3,
        Model4,
    )

    def __init__(self) -> None:
        self._models: tuple[AnomalyModel, ...] | None = None

    def initialize(self) -> None:
        if self._models is None:
            self._models = tuple(
                model_class.load_model() for model_class in self._MODEL_CLASSES
            )

    def get_model_names(self) -> list[str]:
        return [model.name for model in self._get_models()]

    def analyze(self, logs: list[str]) -> AnalysisResult:
        results = [model.predict(logs) for model in self._get_models()]
        return AnalysisResult(
            is_anomaly=self._choose_decision(results), model_results=results
        )

    def _get_models(self) -> tuple[AnomalyModel, ...]:
        if self._models is None:
            raise RuntimeError("Анализатор моделей ещё не инициализирован.")
        return self._models

    # TODO: Подобрать правило объединения прогнозов.
    @staticmethod
    def _choose_decision(results: list[ModelResult]) -> bool | None:
        decisions = [
            result.is_anomaly for result in results if result.is_anomaly is not None
        ]
        return any(decisions) if decisions else None


analyzer = Analyzer()
