from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix='APP_',
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )

    name: str = 'Log Anomaly Detection'
    description: str = 'Детектирование аномалий в логах распределенных систем'
    isolation_forest_path: Path = Path(
        'data/models/isolation_forest_hdfs_v1_inference.pkl'
    )
    frontend_path: Path | None = None
    db_url: SecretStr = Field(validation_alias='DB_URL')
    db_user: str | None = Field(default=None, validation_alias='DB_USER')
    db_password: SecretStr | None = Field(default=None, validation_alias='DB_PASSWORD')

    def connection_url(self) -> URL:
        url = make_url(self.db_url.get_secret_value())
        if url.drivername in {'postgres', 'postgresql'}:
            url = url.set(drivername='postgresql+psycopg')

        if self.db_user is not None:
            url = url.set(username=self.db_user)
        if self.db_password is not None:
            url = url.set(password=self.db_password.get_secret_value())
        return url


settings = Settings()
