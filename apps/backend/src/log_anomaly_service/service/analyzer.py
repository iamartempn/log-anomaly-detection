from log_anomaly_service.service.models import isolation_forest, length_rule
from log_anomaly_service.service.result import AnalysisResult, ModelResult


def choose_decision(_results: list[ModelResult]) -> bool | None:
    return None


def analyze(logs: list[str]) -> AnalysisResult:
    results = [
        isolation_forest.predict(logs),
        length_rule.predict(logs)
    ]
    return AnalysisResult(is_anomaly=choose_decision(results), models=results)
