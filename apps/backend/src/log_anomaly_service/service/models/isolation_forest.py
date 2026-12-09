from log_anomaly_service.service.result import ModelResult


def predict(_logs: list[str]) -> ModelResult:
    return ModelResult(model="isolation_forest")
