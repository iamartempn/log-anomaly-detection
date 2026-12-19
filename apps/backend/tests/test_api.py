from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from log_anomaly_service.service import predictions


def test_info_and_health(client: TestClient) -> None:
    info = client.get('/info')
    assert info.status_code == 200
    assert info.json()['models'] == ['isolation_forest']
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def test_model_routes(client: TestClient) -> None:
    assert client.get('/models').json() == ['isolation_forest']
    response = client.post('/predict/isolation_forest', json={'logs': ['anomaly']})
    assert response.status_code == 200
    assert response.json() == {
        'model': 'isolation_forest',
        'is_anomaly': True,
        'score': None,
    }
    assert client.get('/history').json()['items'][0]['model_results'] == [
        response.json()
    ]


def test_forward_and_history(client: TestClient) -> None:
    for logs, decision in [('anomaly', True), ('normal', False), ('unknown', None)]:
        response = client.post('/forward', json={'logs': [logs]})
        assert response.status_code == 200
        assert response.json() == {
            'is_anomaly': decision,
            'model_results': [
                {'model': 'isolation_forest', 'is_anomaly': decision, 'score': None}
            ],
        }

    first = client.get('/history', params={'limit': 2}).json()
    second = client.get('/history', params={'limit': 2, 'offset': 2}).json()
    assert first['has_more'] is True
    assert second['has_more'] is False
    assert [item['is_anomaly'] for item in first['items']] == [None, False]
    assert second['items'][0]['is_anomaly'] is True
    assert second['items'][0]['duration_ms'] >= 0
    assert second['items'][0]['model_results'][0]['model'] == 'isolation_forest'
    for value, decision in [('false', False), ('true', True)]:
        page = client.get('/history', params={'is_anomaly': value}).json()
        assert [item['is_anomaly'] for item in page['items']] == [decision]


def test_stats(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = client.get('/stats')
    assert empty.status_code == 200
    assert empty.json() == {
        'total_calls': 0,
        'anomaly_calls': 0,
        'normal_calls': 0,
        'undecided_calls': 0,
        'p50_ms': None,
        'p95_ms': None,
        'p99_ms': None,
    }

    ticks = iter([0.0, 0.01, 0.0, 0.03, 0.0, 0.02])
    monkeypatch.setattr(predictions, 'perf_counter', lambda: next(ticks))
    assert client.post('/forward', json={'logs': ['normal']}).status_code == 200
    single = client.get('/stats').json()
    assert [single[key] for key in ('p50_ms', 'p95_ms', 'p99_ms')] == [10.0] * 3

    assert client.post('/forward', json={'logs': ['unknown']}).status_code == 200
    assert client.post('/predict/isolation_forest', json={'logs': ['anomaly']}).status_code == 200
    assert client.post('/forward', json={'logs': []}).status_code == 422
    stats = client.get('/stats').json()
    assert stats == {
        'total_calls': 3,
        'anomaly_calls': 1,
        'normal_calls': 1,
        'undecided_calls': 1,
        'p50_ms': 20.0,
        'p95_ms': 29.0,
        'p99_ms': 29.8,
    }


def test_validation(client: TestClient) -> None:
    assert client.post('/forward', json={'logs': []}).status_code == 422
    invalid = client.post('/forward', json={'logs': ['invalid']})
    assert invalid.status_code == 422
    assert invalid.json() == {'detail': 'Некорректный лог.'}
    assert client.get('/history', params={'limit': 101}).status_code == 422
    assert client.get('/history', params={'offset': -1}).status_code == 422
    assert client.get('/history').json()['items'] == []


def test_delete_requires_valid_token(client: TestClient) -> None:
    from log_anomaly_service.api.auth import ISSUER, auth_settings

    assert client.post('/forward', json={'logs': ['anomaly']}).status_code == 200
    missing = client.delete('/history')
    assert missing.status_code == 401
    assert missing.headers['WWW-Authenticate'] == 'Bearer'
    assert (
        client.delete(
            '/history', headers={'Authorization': 'Bearer invalid'}
        ).status_code
        == 401
    )
    assert client.post('/token', auth=('admin', 'wrong')).status_code == 401

    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            'sub': 'admin',
            'iss': ISSUER,
            'iat': now - timedelta(minutes=20),
            'exp': now - timedelta(minutes=5),
        },
        auth_settings.jwt_secret.get_secret_value(),
        algorithm='HS256',
    )
    assert (
        client.delete(
            '/history', headers={'Authorization': f'Bearer {expired}'}
        ).status_code
        == 401
    )
    assert len(client.get('/history').json()['items']) == 1

    token = client.post(
        '/token', auth=('admin', auth_settings.admin_password.get_secret_value())
    )
    assert token.status_code == 200
    assert token.headers['Cache-Control'] == 'no-store'
    assert token.json()['expires_in'] == 900
    access_token = token.json()['access_token']
    deleted = client.delete(
        '/history', headers={'Authorization': f'Bearer {access_token}'}
    )
    assert deleted.status_code == 204
    assert deleted.content == b''
    assert client.get('/history').json()['items'] == []
    stats = client.get('/stats').json()
    assert stats['total_calls'] == 0
    assert stats['p95_ms'] is None
