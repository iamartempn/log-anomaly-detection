import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = '0001_prediction_history'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'prediction_history',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('duration_ms', sa.Double(), nullable=False),
        sa.Column('is_anomaly', sa.Boolean(), nullable=True),
        sa.Column(
            'model_results',
            sa.JSON().with_variant(JSONB(), 'postgresql'),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table('prediction_history')
