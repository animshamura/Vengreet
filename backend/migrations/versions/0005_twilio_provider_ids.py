"""twilio provider ids and status

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("calls") as batch:
        batch.add_column(sa.Column("provider_call_id", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("provider_status", sa.String(length=30), nullable=True))
        batch.create_unique_constraint("uq_calls_provider_call_id", ["provider_call_id"])


def downgrade() -> None:
    with op.batch_alter_table("calls") as batch:
        batch.drop_constraint("uq_calls_provider_call_id", type_="unique")
        batch.drop_column("provider_status")
        batch.drop_column("provider_call_id")
