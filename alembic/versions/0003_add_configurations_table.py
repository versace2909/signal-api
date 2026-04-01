"""add configurations table

Revision ID: 0003
Revises: 0002
Create Date: 2026-04-02 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "configurations",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("key", sa.String(100), nullable=False),
        sa.Column("value", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
    )
    op.create_index("ix_configurations_key", "configurations", ["key"])

    # Seed the default simulation_id
    op.execute(
        """
        INSERT INTO configurations (key, value, description)
        VALUES ('simulation_id', 'sim_25dbc150b3a1', 'MiroShark simulation ID used for price trend predictions')
        """
    )


def downgrade() -> None:
    op.drop_index("ix_configurations_key", table_name="configurations")
    op.drop_table("configurations")
