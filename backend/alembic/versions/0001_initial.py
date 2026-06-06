"""initial phase 1 schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-17 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # enums
    user_role = sa.Enum(
        "owner", "manager", "veterinarian", "nutritionist", "worker", "accountant",
        name="user_role",
    )
    animal_sex = sa.Enum("female", "male", name="animal_sex")
    animal_status = sa.Enum(
        "active", "lactating", "dry", "pregnant", "sold", "dead", "culled",
        name="animal_status",
    )
    death_disposition = sa.Enum(
        "natural", "culled", "accident", "unknown", name="death_disposition"
    )
    txn_direction = sa.Enum("purchase", "sale", name="txn_direction")
    shift = sa.Enum("morning", "midday", "evening", name="shift")
    inventory_category = sa.Enum(
        "feed", "supplies", "medicine", "chemicals", "other", name="inventory_category"
    )
    movement_direction = sa.Enum("in", "out", name="movement_direction")

    # users
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("role", user_role, nullable=False, server_default="worker"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_users_email", "users", ["email"])

    # animals
    op.create_table(
        "animals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("tag_number", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=True),
        sa.Column("sex", animal_sex, nullable=False),
        sa.Column("breed", sa.String(80), nullable=True),
        sa.Column("date_of_birth", sa.Date, nullable=True),
        sa.Column("status", animal_status, nullable=False, server_default="active"),
        sa.Column("dam_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=True),
        sa.Column("sire_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=True),
        sa.Column("acquired_on", sa.Date, nullable=True),
        sa.Column("acquired_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("acquired_from", sa.String(255), nullable=True),
        sa.Column("notes", sa.String(2000), nullable=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_animals_tag_number", "animals", ["tag_number"])

    # births
    op.create_table(
        "births",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("calf_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=False, unique=True),
        sa.Column("dam_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=False),
        sa.Column("sire_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=True),
        sa.Column("birth_date", sa.Date, nullable=False),
        sa.Column("alive_at_birth", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # deaths
    op.create_table(
        "deaths",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("animal_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=False, unique=True),
        sa.Column("death_date", sa.Date, nullable=False),
        sa.Column("disposition", death_disposition, nullable=False, server_default="natural"),
        sa.Column("cause", sa.String(255), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # animal transactions
    op.create_table(
        "animal_transactions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("animal_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=False),
        sa.Column("direction", txn_direction, nullable=False),
        sa.Column("transaction_date", sa.Date, nullable=False),
        sa.Column("counterparty", sa.String(255), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # milkings
    op.create_table(
        "milkings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("animal_id", sa.Integer, sa.ForeignKey("animals.id"), nullable=True),
        sa.Column("milking_date", sa.Date, nullable=False),
        sa.Column("shift", shift, nullable=False),
        sa.Column("volume_liters", sa.Numeric(10, 2), nullable=False),
        sa.Column("fat_pct", sa.Numeric(5, 2), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_milkings_milking_date", "milkings", ["milking_date"])
    op.create_index("ix_milkings_date_shift", "milkings", ["milking_date", "shift"])

    # inventory items
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", inventory_category, nullable=False),
        sa.Column("unit", sa.String(32), nullable=False),
        sa.Column("reorder_threshold", sa.Numeric(12, 2), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_inventory_items_name", "inventory_items", ["name"])

    # inventory movements
    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("item_id", sa.Integer, sa.ForeignKey("inventory_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("direction", movement_direction, nullable=False),
        sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=True),
        sa.Column("movement_date", sa.Date, nullable=False),
        sa.Column("source_or_destination", sa.String(255), nullable=True),
        sa.Column("reference", sa.String(255), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_inventory_movements_item_id", "inventory_movements", ["item_id"])
    op.create_index("ix_inventory_movements_movement_date", "inventory_movements", ["movement_date"])


def downgrade() -> None:
    op.drop_table("inventory_movements")
    op.drop_table("inventory_items")
    op.drop_table("milkings")
    op.drop_table("animal_transactions")
    op.drop_table("deaths")
    op.drop_table("births")
    op.drop_table("animals")
    op.drop_table("users")

    for enum_name in [
        "movement_direction", "inventory_category", "shift", "txn_direction",
        "death_disposition", "animal_status", "animal_sex", "user_role",
    ]:
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")
