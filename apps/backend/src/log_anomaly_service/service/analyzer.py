from log_anomaly_service.service.models.base import AnomalyModel
from log_anomaly_service.service.models.isolation_forest import IsolationForestPredictor
from log_anomaly_service.service.result import AnalysisResult, ModelResult


class Analyzer:
    _MODEL_CLASSES: tuple[type[AnomalyModel], ...] = (
        IsolationForestPredictor,
    )

    def __init__(self) -> None:
        self._models: dict[str, AnomalyModel] | None = None

    def initialize(self) -> None:
        if self._models is None:
            models = (model_class.load_model() for model_class in self._MODEL_CLASSES)
            self._models = {model.name: model for model in models}

    def get_model_names(self) -> list[str]:
        return list(self._get_models())

    def analyze(self, logs: list[str], model_name: str | None = None) -> AnalysisResult:
        models = self._get_models()
        selected = models.values() if model_name is None else (models[model_name],)
        results = [model.predict(logs) for model in selected]
        return AnalysisResult(
            is_anomaly=self._choose_decision(results), model_results=results
        )

    def _get_models(self) -> dict[str, AnomalyModel]:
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
