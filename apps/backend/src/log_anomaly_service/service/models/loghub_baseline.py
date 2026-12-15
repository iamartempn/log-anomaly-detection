import re
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from sklearn.ensemble import IsolationForest  # type: ignore[import-untyped]

BLOCK_ID = re.compile(r'\bblk_-?\d+\b')
HEADER = re.compile(r'^\d{6}\s+\d{6}\s+\d+\s+\w+\s+[^:]+:\s*')


def relative_features(counts: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
    length = counts.sum(axis=1)
    return np.column_stack((counts / np.maximum(length[:, None], 1), np.log1p(length)))


def compile_template(template: str) -> re.Pattern[str]:
    return re.compile('.*?'.join(re.escape(part) for part in template.split('[*]')))


@dataclass(frozen=True)
class LogHubBaseline:
    forest: IsolationForest
    threshold: float
    templates: tuple[re.Pattern[str], ...]

    def predict(self, logs: list[str]) -> tuple[bool, float]:
        features = relative_features(count_events(logs, self.templates))
        score = float(-self.forest.score_samples(features)[0])
        return score >= self.threshold, score


def count_events(
    logs: list[str], templates: tuple[re.Pattern[str], ...]
) -> npt.NDArray[np.float32]:
    counts = np.zeros((1, len(templates)), dtype=np.float32)
    blocks: set[str] = set()
    for number, line in enumerate(logs, start=1):
        raw = line.strip()
        if not raw:
            continue
        header = HEADER.match(raw)
        if header is None:
            raise ValueError(
                f'Строка {number}: ожидалась строка лога HDFS с заголовком.'
            )
        message = raw[header.end() :]
        block_ids = BLOCK_ID.findall(message)
        if not block_ids:
            raise ValueError(f'Строка {number}: не найден идентификатор блока HDFS.')
        blocks.update(block_ids)
        if len(blocks) > 1:
            raise ValueError('Передайте логи только одного блока HDFS.')
        for index, pattern in enumerate(templates):
            if pattern.fullmatch(message):
                counts[0, index] += 1
                break
        else:
            raise ValueError(
                f'Строка {number}: событие не соответствует шаблонам LogHub HDFS_v1.'
            )
    if not blocks:
        raise ValueError('Нет строк для анализа.')
    return counts
