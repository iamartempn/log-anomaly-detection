import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest


SEED = 42
TARGET_RECALL = 0.95
N_ESTIMATORS = 100


@dataclass(frozen=True)
class IsolationForestModel:
    forest: IsolationForest
    threshold: float
    cluster_ids: tuple[int, ...]

    def anomaly_scores(self, event_counts: pd.DataFrame) -> np.ndarray:
        if not event_counts.columns.is_unique or set(event_counts.columns) != set(self.cluster_ids):
            raise ValueError("Столбцы должны соответствовать шаблонам Drain3, использованным при обучении.")
        counts = event_counts.loc[:, list(self.cluster_ids)].to_numpy(dtype=np.float32)
        if not np.isfinite(counts).all() or (counts < 0).any():
            raise ValueError("Счётчики событий должны быть конечными и неотрицательными.")
        return -self.forest.score_samples(relative_event_features(counts))

    def predict(self, event_counts: pd.DataFrame) -> np.ndarray:
        return (self.anomaly_scores(event_counts) >= self.threshold).astype(np.int8)


def relative_event_features(event_counts: np.ndarray) -> np.ndarray:
    session_length = event_counts.sum(axis=1)
    relative_counts = event_counts / np.maximum(session_length[:, None], 1)
    return np.column_stack([relative_counts, np.log1p(session_length)])


def fit_isolation_forest(normal_features: np.ndarray, max_samples: int) -> IsolationForest:
    forest = IsolationForest(
        n_estimators=N_ESTIMATORS,
        max_samples=min(max_samples, len(normal_features)),
        random_state=SEED,
        n_jobs=4,
    )
    return forest.fit(normal_features)


def threshold_for_recall(labels: np.ndarray, scores: np.ndarray, target_recall: float) -> float:
    anomaly_scores = scores[labels]
    required_detections = math.ceil(target_recall * len(anomaly_scores))
    boundary = len(anomaly_scores) - required_detections
    return float(np.partition(anomaly_scores, boundary)[boundary])
