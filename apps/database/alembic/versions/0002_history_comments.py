from alembic import op

revision = '0002_history_comments'
down_revision = '0001_prediction_history'
branch_labels = None
depends_on = None

TABLE = 'prediction_history'
COMMENTS = {
    'id': 'Идентификатор записи.',
    'requested_at': 'Время начала анализа.',
    'duration_ms': 'Время анализа без записи в базу, мс.',
    'is_anomaly': 'NULL означает отсутствие решения.',
    'model_results': 'Ответы моделей в порядке вызова.',
}


def upgrade() -> None:
    if not op.get_context().dialect.supports_comments:
        return
    op.create_table_comment(TABLE, 'Успешные вызовы POST /forward.')
    for column, comment in COMMENTS.items():
        op.alter_column(TABLE, column, comment=comment)


def downgrade() -> None:
    if not op.get_context().dialect.supports_comments:
        return
    op.drop_table_comment(TABLE)
    for column in COMMENTS:
        op.alter_column(TABLE, column, comment=None)
