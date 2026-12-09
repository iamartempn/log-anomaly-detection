import argparse
import pickle
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from isolation_forest_common import (
    SEED,
    TARGET_RECALL,
    IsolationForestModel,
    fit_isolation_forest,
    relative_event_features,
    threshold_for_recall,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "loghub" / "HDFS_v1" / "preprocessed"
DRAIN3_DIR = PROJECT_ROOT / "data" / "processed" / "drain3"
MODEL_PATH = PROJECT_ROOT / "data" / "models" / "isolation_forest_hdfs_v1.pkl"
LABELS_FILE = "anomaly_label.csv"
EVENTS_FILE = "events.csv"
TEMPLATES_FILE = "HDFS.log_templates.csv"
MAX_SAMPLES = 2048


def load_sessions(data_dir: Path, drain3_dir: Path) -> pd.DataFrame:
    labels = (
        pd.read_csv(data_dir / LABELS_FILE, usecols=["BlockId", "Label"], dtype=str)
        .set_index("BlockId")["Label"]
        .sort_index()
    )
    if labels.index.hasnans or not labels.index.is_unique or set(labels.unique()) != {"Normal", "Anomaly"}:
        raise ValueError("Ожидались непустые уникальные BlockId и метки Normal или Anomaly.")

    templates = pd.read_csv(drain3_dir / TEMPLATES_FILE, usecols=["cluster_id", "count"], dtype="int64")
    templates = templates.set_index("cluster_id").sort_index()
    cluster_ids = templates.index
    if not cluster_ids.is_unique:
        raise ValueError("В таблице шаблонов Drain3 повторяются cluster_id.")
    event_counts = np.zeros((len(labels), len(cluster_ids)), dtype=np.int32)
    cluster_counts = np.zeros(len(cluster_ids), dtype=np.int64)

    with pd.read_csv(
        drain3_dir / EVENTS_FILE,
        usecols=["block_id", "cluster_id"],
        dtype={"block_id": str, "cluster_id": "int64"},
        chunksize=500_000,
    ) as chunks:
        for events in chunks:
            if events["block_id"].isna().any():
                raise ValueError("В events.csv найдены строки без ID блока.")
            block_positions = labels.index.get_indexer(events["block_id"])
            cluster_positions = cluster_ids.get_indexer(events["cluster_id"])
            if (cluster_positions < 0).any():
                raise ValueError("В events.csv найдены cluster_id, которых нет в таблице шаблонов Drain3.")

            cluster_counts += np.bincount(cluster_positions, minlength=len(cluster_ids))
            labeled_events = block_positions >= 0
            np.add.at(event_counts, (block_positions[labeled_events], cluster_positions[labeled_events]), 1)

    if not np.array_equal(cluster_counts, templates["count"].to_numpy()):
        raise ValueError("Частоты cluster_id в events.csv и таблице шаблонов Drain3 различаются.")

    has_events = event_counts.any(axis=1)
    sessions = pd.DataFrame(event_counts[has_events], index=labels.index[has_events], columns=cluster_ids)
    sessions["Label"] = labels.loc[sessions.index]
    return sessions


def split_sessions(is_anomaly: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    train_idx, holdout_idx = train_test_split(
        np.arange(len(is_anomaly)), test_size=0.4, stratify=is_anomaly, random_state=SEED,
    )
    val_idx, test_idx = train_test_split(
        holdout_idx, test_size=0.5, stratify=is_anomaly[holdout_idx], random_state=SEED,
    )
    return train_idx, val_idx, test_idx


def train_model(data_dir: Path = DATA_DIR, drain3_dir: Path = DRAIN3_DIR) -> IsolationForestModel:
    sessions = load_sessions(data_dir, drain3_dir)
    is_anomaly = sessions["Label"].eq("Anomaly").to_numpy()
    train_idx, val_idx, _ = split_sessions(is_anomaly)
    train_normal_idx = train_idx[~is_anomaly[train_idx]]

    event_counts = sessions.drop(columns="Label")
    train_features = relative_event_features(event_counts.iloc[train_normal_idx].to_numpy(dtype=np.float32))
    val_features = relative_event_features(event_counts.iloc[val_idx].to_numpy(dtype=np.float32))

    forest = fit_isolation_forest(train_features, MAX_SAMPLES)
    val_scores = -forest.score_samples(val_features)
    threshold = threshold_for_recall(is_anomaly[val_idx], val_scores, TARGET_RECALL)
    return IsolationForestModel(forest, threshold, tuple(event_counts.columns))


def save_model(model: IsolationForestModel, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary_path = Path(directory) / path.name
        with temporary_path.open("wb") as file:
            pickle.dump(model, file, protocol=pickle.HIGHEST_PROTOCOL)
        temporary_path.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--drain3-dir", type=Path, default=DRAIN3_DIR)
    parser.add_argument("--model-path", type=Path, default=MODEL_PATH)
    args = parser.parse_args()
    save_model(train_model(args.data_dir, args.drain3_dir), args.model_path)
