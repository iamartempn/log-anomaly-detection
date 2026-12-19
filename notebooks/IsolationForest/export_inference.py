import argparse
import csv
import sys
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

import cloudpickle
import numpy as np
from drain3 import TemplateMiner
from isolation_forest_common import relative_event_features
from isolation_forest_hdfs_v1 import DATA_DIR, PROJECT_ROOT, train_model
from sklearn.ensemble import IsolationForest

sys.path.insert(0, str(PROJECT_ROOT))
drain3_pipeline = import_module('notebooks.Drain3.Drain3')

DEFAULT_LOG = DATA_DIR.parent / 'HDFS.log'
DEFAULT_MODEL = (
    PROJECT_ROOT / 'apps/models/isolation_forest/isolation_forest_hdfs_v1_inference.pkl'
)


@dataclass(frozen=True)
class InferenceModel:
    forest: IsolationForest
    threshold: float
    cluster_positions: dict[int, int]
    miner: TemplateMiner

    def predict(self, logs: list[str]) -> tuple[bool, float]:
        if not logs:
            raise ValueError('Передайте хотя бы одну строку лога.')
        counts = np.zeros((1, len(self.cluster_positions)), dtype=np.float32)
        block_id = None
        for index, line in enumerate(logs, start=1):
            try:
                entry = drain3_pipeline.LogEntry(line, index)
            except (ValueError, AttributeError) as error:
                raise ValueError(f'Некорректная строка лога: {index}.') from error
            if block_id is not None and entry.block_id != block_id:
                raise ValueError('Все строки должны относиться к одному блоку HDFS.')
            block_id = entry.block_id
            cluster = self.miner.match(entry.prepared_message, full_search_strategy='fallback')
            if cluster is None:
                raise ValueError(f'Для строки {index} не найден шаблон Drain3.')
            counts[0, self.cluster_positions[cluster.cluster_id]] += 1

        score = float(-self.forest.score_samples(relative_event_features(counts))[0])
        return score >= self.threshold, score


def export_inference(log_path: Path, data_dir: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError(f'Файл уже существует: {output}. Укажите другой путь.')
    miner = drain3_pipeline.create_miner()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        workdir = Path(tmp)
        with (
            log_path.open(encoding='utf-8') as raw_logs,
            (workdir / 'events.csv').open('w', encoding='utf-8', newline='') as events,
        ):
            writer = csv.writer(events)
            writer.writerow(('block_id', 'cluster_id'))
            for index, line in enumerate(raw_logs, start=1):
                entry = drain3_pipeline.LogEntry(line, index)
                result = miner.add_log_message(entry.prepared_message)
                writer.writerow((entry.block_id, result['cluster_id']))
                if index % 1_000_000 == 0:
                    print(f'Обработано строк: {index:,}', flush=True)
        drain3_pipeline.save_templates(miner, workdir / 'HDFS.log_templates.csv')
        fitted = train_model(data_dir, workdir)
        model = InferenceModel(
            fitted.forest,
            fitted.threshold,
            {cluster_id: index for index, cluster_id in enumerate(fitted.cluster_ids)},
            miner,
        )
        # Код обработки логов нужен в контейнере, где нет папки notebooks.
        cloudpickle.register_pickle_by_value(drain3_pipeline)
        cloudpickle.register_pickle_by_value(sys.modules[relative_event_features.__module__])
        model_path = workdir / output.name
        with model_path.open('wb') as file:
            cloudpickle.dump(model, file)
        output.hardlink_to(model_path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Обучить и экспортировать модель для FastAPI')
    parser.add_argument('--log-path', type=Path, default=DEFAULT_LOG)
    parser.add_argument('--data-dir', type=Path, default=DATA_DIR)
    parser.add_argument('--output', type=Path, default=DEFAULT_MODEL)
    args = parser.parse_args()
    export_inference(args.log_path, args.data_dir, args.output)
    print(f'Модель сохранена: {args.output}')
