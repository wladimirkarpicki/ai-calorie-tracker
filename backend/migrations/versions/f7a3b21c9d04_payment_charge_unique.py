"""payment provider_charge_id unique index

Revision ID: f7a3b21c9d04
Revises: 5b0219059e87
Create Date: 2026-11-09 18:40:00.000000

Защита от двойной выдачи Pro при параллельных вебхуках (аудит H-4):
один провайдерный charge не может быть применён дважды. NULL-значения
в SQLite и PostgreSQL различны, поэтому pending-платежи без charge
индекс не ограничивает.
"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f7a3b21c9d04'
down_revision: str | None = '5b0219059e87'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index('uq_payments_provider_charge_id', 'payments',
                    ['provider_charge_id'], unique=True)


def downgrade() -> None:
    op.drop_index('uq_payments_provider_charge_id', table_name='payments')
