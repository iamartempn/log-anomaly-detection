from datetime import datetime

from sqlalchemy import JSON, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class PredictionHistory(Base):
    __tablename__ = 'prediction_history'
    __table_args__ = {'comment': 'Успешные вызовы POST /forward.'}

    id: Mapped[int] = mapped_column(primary_key=True, comment='Идентификатор записи.')
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment='Время начала анализа.'
    )
    duration_ms: Mapped[float] = mapped_column(comment='Время анализа без записи в базу, мс.')
    is_anomaly: Mapped[bool | None] = mapped_column(comment='NULL означает отсутствие решения.')
    model_results: Mapped[list[dict[str, str | bool | float | None]]] = mapped_column(
        JSON().with_variant(JSONB(), 'postgresql'), comment='Ответы моделей в порядке вызова.'
    )
