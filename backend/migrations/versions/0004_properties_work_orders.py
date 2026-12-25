"""properties and work-order context

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "properties",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("org_id", sa.String(36), nullable=False),
        sa.Column("address", sa.String(300), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("state", sa.String(100), nullable=False),
        sa.Column("postal_code", sa.String(20), nullable=False),
        sa.Column("property_type", sa.String(50), nullable=False),
        sa.Column("occupancy_status", sa.String(30), nullable=False),
        sa.Column("exterior_condition", sa.String(30), nullable=True),
        sa.Column("lockbox_code", sa.String(100), nullable=True),
        sa.Column("access_notes", sa.Text(), nullable=True),
        sa.Column("last_inspected_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("properties") as batch:
        batch.create_index(batch.f("ix_properties_org_id"), ["org_id"], unique=False)

    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("property_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("work_order_type", sa.String(20), nullable=False,
                                  server_default="maintenance"))
        batch.create_index(batch.f("ix_tasks_property_id"), ["property_id"], unique=False)
        batch.create_foreign_key("fk_tasks_property_id", "properties", ["property_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.drop_constraint("fk_tasks_property_id", type_="foreignkey")
        batch.drop_index(batch.f("ix_tasks_property_id"))
        batch.drop_column("work_order_type")
        batch.drop_column("property_id")
    with op.batch_alter_table("properties") as batch:
        batch.drop_index(batch.f("ix_properties_org_id"))
    op.drop_table("properties")
