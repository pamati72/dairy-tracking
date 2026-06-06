"""add animal_history table

Revision ID: 0003_animal_history
Revises: 0002_import_jobs
Create Date: 2026-05-18 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_animal_history"
down_revision: Union[str, None] = "0002_import_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    change_source = sa.Enum(
        "manual", "import", "birth", "death", "sale", "purchase", "system",
        name="change_source",
    )
    # animal_sex and animal_status enums already exist (from 0001)

    op.create_table(
        "animal_history",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("animal_id", sa.Integer, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("tag_number", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=True),
        sa.Column("sex", sa.Enum(name="animal_sex", create_type=False), nullable=False),
        sa.Column("breed", sa.String(80), nullable=True),
        sa.Column("date_of_birth", sa.Date, nullable=True),
        sa.Column("status", sa.Enum(name="animal_status", create_type=False), nullable=False),
        sa.Column("dam_id", sa.Integer, nullable=True),
        sa.Column("sire_id", sa.Integer, nullable=True),
        sa.Column("acquired_on", sa.Date, nullable=True),
        sa.Column("acquired_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("acquired_from", sa.String(255), nullable=True),
        sa.Column("notes", sa.String(2000), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=False),
        sa.Column("change_source", change_source, nullable=False, server_default="manual"),
        sa.Column("changed_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("changed_fields", sa.String(1000), nullable=True),
    )
    op.create_index("ix_animal_history_animal_id", "animal_history", ["animal_id"])
    op.create_index("ix_animal_history_valid_to", "animal_history", ["valid_to"])
    op.create_unique_constraint(
        "uq_animal_history_animal_version", "animal_history", ["animal_id", "version"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_animal_history_animal_version", "animal_history")
    op.drop_table("animal_history")
    op.execute("DROP TYPE IF EXISTS change_source")
