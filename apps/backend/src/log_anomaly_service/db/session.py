from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from log_anomaly_service.settings import settings

session_factory = sessionmaker()


@contextmanager
def database_lifespan() -> Iterator[None]:
    engine = create_engine(settings.connection_url(), pool_pre_ping=True)
    session_factory.configure(bind=engine)
    try:
        yield
    finally:
        session_factory.configure(bind=None)
        engine.dispose()
