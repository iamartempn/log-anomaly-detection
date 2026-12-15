from datetime import UTC, datetime, timedelta
from secrets import compare_digest
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBasic,
    HTTPBasicCredentials,
    HTTPBearer,
)
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from log_anomaly_service.api.schemas import TokenResponse


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='APP_', hide_input_in_errors=True)

    admin_user: str = 'admin'
    admin_password: SecretStr = Field(min_length=24)
    jwt_secret: SecretStr = Field(min_length=32)


auth_settings = AuthSettings()

basic = HTTPBasic()
bearer = HTTPBearer(auto_error=False)
ISSUER = 'log-anomaly-service'
TOKEN_TTL = timedelta(minutes=15)


def issue_token(
    credentials: Annotated[HTTPBasicCredentials, Depends(basic)],
) -> TokenResponse:
    valid_user = compare_digest(
        credentials.username.encode(), auth_settings.admin_user.encode()
    )
    valid_password = compare_digest(
        credentials.password.encode(),
        auth_settings.admin_password.get_secret_value().encode(),
    )
    if not (valid_user and valid_password):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            'Неверный логин или пароль.',
            headers={'WWW-Authenticate': 'Basic'},
        )

    now = datetime.now(UTC)
    token = jwt.encode(
        {
            'sub': auth_settings.admin_user,
            'iss': ISSUER,
            'iat': now,
            'exp': now + TOKEN_TTL,
        },
        auth_settings.jwt_secret.get_secret_value(),
        algorithm='HS256',
    )
    return TokenResponse(access_token=token, expires_in=int(TOKEN_TTL.total_seconds()))


def require_admin(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    error = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        'Требуется действующий токен администратора.',
        headers={'WWW-Authenticate': 'Bearer'},
    )
    if credentials is None:
        raise error
    try:
        claims = jwt.decode(
            credentials.credentials,
            auth_settings.jwt_secret.get_secret_value(),
            algorithms=['HS256'],
            issuer=ISSUER,
            options={'require': ['sub', 'iss', 'iat', 'exp']},
        )
    except jwt.InvalidTokenError as exc:
        raise error from exc
    if claims['sub'] != auth_settings.admin_user:
        raise error
