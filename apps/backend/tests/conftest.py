from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    url = f'sqlite:///{tmp_path / "test.db"}'
    monkeypatch.setenv('DB_URL', url)
    monkeypatch.setenv('APP_ADMIN_USER', 'admin')
    monkeypatch.setenv('APP_ADMIN_PASSWORD', 'test-password-not-for-use')
    monkeypatch.setenv('APP_JWT_SECRET', 'test-key-not-for-production-0000')

    from log_anomaly_service.main import app
    from log_anomaly_service.service.analyzer import analyzer
    from log_anomaly_service.service.errors import InvalidLogsError
    from log_anomaly_service.service.models.isolation_forest import (
        IsolationForestPredictor,
    )
    from log_anomaly_service.service.result import ModelResult
    from log_anomaly_service.settings import settings

    class TestModel:
        name = IsolationForestPredictor.name

        def predict(self, logs: list[str]) -> ModelResult:
            if logs == ['invalid']:
                raise InvalidLogsError('Некорректный лог.')
            decision = None if logs == ['unknown'] else logs == ['anomaly']
            return ModelResult(model=self.name, is_anomaly=decision, score=None)

    monkeypatch.setattr(settings, 'db_url', SecretStr(url))
    monkeypatch.setattr(settings, 'db_user', None)
    monkeypatch.setattr(settings, 'db_password', None)
    model = TestModel()
    monkeypatch.setattr(analyzer, '_models', {model.name: model})
    config = (
        Path(__file__).resolve().parents[2] / 'database' / 'alembic' / 'alembic.ini'
    )
    command.upgrade(Config(str(config)), 'head')
    with TestClient(app) as test_client:
        yield test_client
