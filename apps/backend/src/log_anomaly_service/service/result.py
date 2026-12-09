from pydantic import BaseModel


class ModelResult(BaseModel):
    model: str
    is_anomaly: bool | None = None
    score: float | None = None


class AnalysisResult(BaseModel):
    is_anomaly: bool | None
    model_results: list[ModelResult]
