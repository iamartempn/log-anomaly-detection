import numpy as np
import pytest

from log_anomaly_service.service.models.loghub_baseline import (
    compile_template,
    count_events,
)

RECEIVE = '081109 203615 148 INFO dfs.DataNode$DataXceiver: Receiving block blk_-1 src: /10.0.0.1 dest: /10.0.0.2'
ALLOCATE = '081109 203615 33 INFO dfs.FSNamesystem: BLOCK* NameSystem.allocateBlock: /user/file. blk_-1'
TEMPLATES = tuple(
    compile_template(template)
    for template in (
        '[*]Receiving block[*]src:[*]dest:[*]',
        '[*]BLOCK* NameSystem[*]allocateBlock:[*]',
    )
)


def test_counts_loghub_templates() -> None:
    np.testing.assert_array_equal(
        count_events([RECEIVE, '', ALLOCATE, RECEIVE], TEMPLATES), [[2, 1]]
    )


def test_rejects_mixed_blocks() -> None:
    with pytest.raises(ValueError, match='только одного блока'):
        count_events([RECEIVE, ALLOCATE.replace('blk_-1', 'blk_-2')], TEMPLATES)


def test_rejects_unknown_events() -> None:
    with pytest.raises(ValueError, match='не соответствует шаблонам'):
        count_events([RECEIVE.replace('Receiving block', 'Unknown block')], TEMPLATES)
