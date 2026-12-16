from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from log_anomaly_service.db.models import PredictionHistory


def list_history(
    session: Session,
    *,
    limit: int,
    offset: int,
    is_anomaly: bool | None,
) -> list[PredictionHistory]:
    query = select(PredictionHistory)
    if is_anomaly is not None:
        query = query.where(PredictionHistory.is_anomaly.is_(is_anomaly))
    query = query.order_by(PredictionHistory.id.desc()).offset(offset).limit(limit)
    return list(session.scalars(query))


def clear_history(session: Session) -> None:
    with session.begin():
        session.execute(delete(PredictionHistory))
