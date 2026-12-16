from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )

    name: str = "Log Anomaly Detection"
    description: str = "Детектирование аномалий в логах распределённых систем"
    isolation_forest_path: Path = Path(
        "models/isolation_forest/isolation_forest_hdfs_v1_inference.pkl"
    )
    frontend_path: Path | None = None
    db_url: SecretStr = Field(validation_alias="DB_URL")
    db_user: str | None = Field(default=None, validation_alias="DB_USER")
    db_password: SecretStr | None = Field(default=None, validation_alias="DB_PASSWORD")

    def connection_url(self) -> URL:
        url = make_url(self.db_url.get_secret_value())
        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")

        return url.set(
            username=self.db_user,
            password=self.db_password.get_secret_value()
            if self.db_password is not None
            else None,
        )


settings = Settings()
