"""funnel events table

Revision ID: b2c3d4e5f6a7
Revises: f7a3b21c9d04
Create Date: 2026-11-10 03:45:00.000000

Воронка из issue #11 (docs/24): start / onboarding_complete /
first_meal / paid.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'b2c3d4e5f6a7'
down_revision: str | None = 'f7a3b21c9d04'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'events',
        # ВАЖНО: Integer, не BigInteger. На SQLite BigInteger не является
        # rowid-алиасом, и INSERT падает с NOT NULL constraint failed:
        # events.id (баг того же класса, что meals.id в round 5; поймал
        # живой стенд, pytest его не видел - тесты строят схему из модели).
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(length=32), nullable=False),
        sa.Column('meta', sa.String(length=128), nullable=True),
        sa.Column('ts', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_events_user_name', 'events', ['user_id', 'name'])


def downgrade() -> None:
    op.drop_index('ix_events_user_name', table_name='events')
    op.drop_table('events')
