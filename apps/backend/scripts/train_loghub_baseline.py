import argparse
import csv
import math
import pickle
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import numpy.typing as npt
from sklearn.ensemble import IsolationForest  # type: ignore[import-untyped]
from sklearn.model_selection import train_test_split  # type: ignore[import-untyped]

from log_anomaly_service.service.models.loghub_baseline import (
    LogHubBaseline,
    compile_template,
    relative_features,
)

SEED = 42
TARGET_RECALL = 0.95


def read_data(
    path: Path, events: tuple[str, ...]
) -> tuple[npt.NDArray[np.float32], npt.NDArray[np.bool_]]:
    with (path / 'anomaly_label.csv').open(newline='', encoding='utf-8-sig') as file:
        labels = {row['BlockId']: row['Label'] for row in csv.DictReader(file)}

    counts = np.empty((len(labels), len(events)), dtype=np.float32)
    anomalies = np.empty(len(labels), dtype=np.bool_)
    seen: set[str] = set()
    with (path / 'Event_occurrence_matrix.csv').open(
        newline='', encoding='utf-8-sig'
    ) as file:
        for index, row in enumerate(csv.DictReader(file)):
            block = row['BlockId']
            if block in seen or labels.get(block) not in ('Normal', 'Anomaly'):
                raise ValueError(f'Повторяющийся блок или неизвестная метка: {block}')
            seen.add(block)
            counts[index] = [int(row[event]) for event in events]
            anomalies[index] = labels[block] == 'Anomaly'
    if seen != labels.keys():
        raise ValueError('Набор блоков в матрице событий и таблице меток различается.')
    return counts, anomalies


def train(path: Path) -> LogHubBaseline:
    with (path / 'HDFS.log_templates.csv').open(
        newline='', encoding='utf-8-sig'
    ) as file:
        templates = {
            row['EventId']: compile_template(row['EventTemplate'])
            for row in csv.DictReader(file)
        }

    counts, anomalies = read_data(path, tuple(templates))
    features = relative_features(counts)
    train, holdout = train_test_split(
        np.arange(len(anomalies)), test_size=0.4, stratify=anomalies, random_state=SEED
    )
    validation, test = train_test_split(
        holdout, test_size=0.5, stratify=anomalies[holdout], random_state=SEED
    )
    forest = IsolationForest(
        n_estimators=100, max_samples=2048, random_state=SEED, n_jobs=4
    )
    forest.fit(features[train[~anomalies[train]]])
    scores = -forest.score_samples(features[validation[anomalies[validation]]])
    boundary = len(scores) - math.ceil(TARGET_RECALL * len(scores))
    threshold = float(np.partition(scores, boundary)[boundary])
    predictions = -forest.score_samples(features[test]) >= threshold
    print(f'Сессий: {len(anomalies)}; тест: {len(test)}; порог: {threshold:.6f}')
    print(
        f'Recall: {predictions[anomalies[test]].mean():.3f}; FPR: {predictions[~anomalies[test]].mean():.3f}'
    )
    return LogHubBaseline(forest, threshold, tuple(templates.values()))


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Обучить Isolation Forest на матрице событий LogHub HDFS_v1.'
    )
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Выходной файл уже существует. Укажите другой путь.')
    model = train(args.data_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=args.output.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            pickle.dump(model, file, protocol=pickle.HIGHEST_PROTOCOL)
            file.flush()
            temporary.chmod(0o644)
            args.output.hardlink_to(temporary)
        finally:
            temporary.unlink()
    print(args.output)


if __name__ == '__main__':
    main()
