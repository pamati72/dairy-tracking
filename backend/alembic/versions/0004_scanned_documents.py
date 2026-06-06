"""add scanned_documents table

Revision ID: 0004_scanned_documents
Revises: 0003_animal_history
Create Date: 2026-05-18 03:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_scanned_documents"
down_revision: Union[str, None] = "0003_animal_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scanned_documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_type", sa.String(50), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_content_b64", sa.Text, nullable=False),
        sa.Column("file_size_bytes", sa.Integer, nullable=False),
        sa.Column("engine_name", sa.String(50), nullable=False),
        sa.Column("overall_confidence", sa.Float, nullable=False),
        sa.Column("extraction_result", sa.JSON, nullable=False),
        sa.Column("linked_entity_type", sa.String(50), nullable=True),
        sa.Column("linked_entity_id", sa.Integer, nullable=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_scanned_documents_document_type", "scanned_documents", ["document_type"])
    op.create_index("ix_scanned_documents_linked_entity_type", "scanned_documents", ["linked_entity_type"])
    op.create_index("ix_scanned_documents_created_at", "scanned_documents", ["created_at"])


def downgrade() -> None:
    op.drop_table("scanned_documents")
