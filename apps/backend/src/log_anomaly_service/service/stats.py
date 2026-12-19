from collections import Counter
from dataclasses import dataclass
from statistics import quantiles

from sqlalchemy import select
from sqlalchemy.orm import Session

from log_anomaly_service.db.models import PredictionHistory


@dataclass(frozen=True)
class PredictionStats:
    total_calls: int
    anomaly_calls: int
    normal_calls: int
    undecided_calls: int
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None


def get_prediction_stats(session: Session) -> PredictionStats:
    query = select(PredictionHistory.duration_ms, PredictionHistory.is_anomaly)
    durations: list[float] = []
    decisions: Counter[bool | None] = Counter()
    for duration_ms, is_anomaly in session.execute(query.execution_options(yield_per=1000)):
        durations.append(duration_ms)
        decisions[is_anomaly] += 1

    p50: float | None = None
    p95: float | None = None
    p99: float | None = None
    if len(durations) == 1:
        p50 = p95 = p99 = durations[0]
    elif durations:
        percentiles = quantiles(durations, n=100, method='inclusive')
        p50, p95, p99 = percentiles[49], percentiles[94], percentiles[98]

    return PredictionStats(
        total_calls=len(durations),
        anomaly_calls=decisions[True],
        normal_calls=decisions[False],
        undecided_calls=decisions[None],
        p50_ms=p50,
        p95_ms=p95,
        p99_ms=p99,
    )
