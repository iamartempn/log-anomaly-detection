from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient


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
