from datetime import UTC, datetime
from time import perf_counter

from log_anomaly_service.db.models import PredictionHistory
from log_anomaly_service.db.session import session_factory
from log_anomaly_service.service.analyzer import analyzer
from log_anomaly_service.service.result import AnalysisResult


def predict(logs: list[str], model_name: str | None = None) -> AnalysisResult:
    requested_at = datetime.now(UTC)
    started = perf_counter()
    result = analyzer.analyze(logs, model_name)
    duration_ms = (perf_counter() - started) * 1000

    with session_factory.begin() as session:
        session.add(
            PredictionHistory(
                requested_at=requested_at,
                duration_ms=duration_ms,
                is_anomaly=result.is_anomaly,
                model_results=[
                    item.model_dump(mode="json") for item in result.model_results
                ],
            )
        )
    return result
