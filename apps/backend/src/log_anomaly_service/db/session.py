from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from log_anomaly_service.settings import settings


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[dict[str, Engine]]:
    engine = create_engine(settings.connection_url(), pool_pre_ping=True)
    try:
        yield {"db_engine": engine}
    finally:
        engine.dispose()


def get_session(request: Request) -> Iterator[Session]:
    engine: Engine = request.state.db_engine
    with Session(engine) as session:
        yield session


DatabaseSession = Annotated[Session, Depends(get_session)]
