"""add vendors, document types catalogue, documents pipeline, AP workflow

Revision ID: 0005_documents_and_ap
Revises: 0004_scanned_documents
Create Date: 2026-05-20 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_documents_and_ap"
down_revision: Union[str, None] = "0004_scanned_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ----- vendors -----
    op.create_table(
        "vendors",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("name_normalized", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.Column("address", sa.String(500), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index("ix_vendors_name_normalized", "vendors",
                    ["name_normalized"], unique=True)

    # ----- document_types -----
    document_type_kind = sa.Enum(
        "delivery_receipt", "invoice", "other",
        name="document_type_kind",
    )

    op.create_table(
        "document_types",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("kind", document_type_kind, nullable=False, server_default="other"),
        sa.Column("description", sa.String(1000), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index("ix_document_types_code", "document_types", ["code"], unique=True)

    # ----- document_type_fields -----
    field_data_type = sa.Enum(
        "string", "number", "date", "bool",
        name="field_data_type",
    )

    op.create_table(
        "document_type_fields",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_type_id", sa.Integer,
                  sa.ForeignKey("document_types.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("field_name", sa.String(64), nullable=False),
        sa.Column("data_type", field_data_type, nullable=False, server_default="string"),
        sa.Column("is_required", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("synonyms", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("display_order", sa.Integer, nullable=False, server_default="0"),
    )
    op.create_index("ix_document_type_fields_document_type_id",
                    "document_type_fields", ["document_type_id"])

    # ----- documents -----
    document_status = sa.Enum(
        "extracted", "matched", "approved", "paid", "rejected",
        name="document_status",
    )

    op.create_table(
        "documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_type_id", sa.Integer,
                  sa.ForeignKey("document_types.id"), nullable=False),
        sa.Column("vendor_id", sa.Integer, sa.ForeignKey("vendors.id"), nullable=True),
        sa.Column("document_date", sa.Date, nullable=True),
        sa.Column("reference_number", sa.String(128), nullable=True),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer, nullable=False),
        sa.Column("engine_name", sa.String(50), nullable=False),
        sa.Column("overall_confidence", sa.Float, nullable=False, server_default="0"),
        sa.Column("extracted_fields", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("raw_text", sa.Text, nullable=False, server_default=""),
        sa.Column("warnings", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("status", document_status, nullable=False, server_default="extracted"),
        sa.Column("uploaded_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index("ix_documents_document_type_id", "documents", ["document_type_id"])
    op.create_index("ix_documents_vendor_id", "documents", ["vendor_id"])
    op.create_index("ix_documents_document_date", "documents", ["document_date"])
    op.create_index("ix_documents_reference_number", "documents", ["reference_number"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_index("ix_documents_uploaded_at", "documents", ["uploaded_at"])

    # ----- document_line_items -----
    op.create_table(
        "document_line_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_id", sa.Integer,
                  sa.ForeignKey("documents.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("item_name", sa.String(255), nullable=False),
        sa.Column("item_name_normalized", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=True),
        sa.Column("unit", sa.String(32), nullable=True),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("total", sa.Numeric(14, 2), nullable=True),
    )
    op.create_index("ix_document_line_items_document_id",
                    "document_line_items", ["document_id"])
    op.create_index("ix_document_line_items_item_name_normalized",
                    "document_line_items", ["item_name_normalized"])

    # ----- document_matches -----
    match_type = sa.Enum("auto", "manual", name="match_type")

    op.create_table(
        "document_matches",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("delivery_receipt_id", sa.Integer,
                  sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("invoice_id", sa.Integer,
                  sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("match_type", match_type, nullable=False),
        sa.Column("confidence", sa.Float, nullable=False, server_default="1.0"),
        sa.Column("matched_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("notes", sa.String(1000), nullable=True),
    )
    op.create_index("ix_document_matches_delivery_receipt_id",
                    "document_matches", ["delivery_receipt_id"])
    op.create_index("ix_document_matches_invoice_id",
                    "document_matches", ["invoice_id"])
    op.create_index("ix_doc_match_pair", "document_matches",
                    ["delivery_receipt_id", "invoice_id"])

    # ----- approvals -----
    approval_action = sa.Enum("approved", "rejected", name="approval_action")

    op.create_table(
        "approvals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("document_match_id", sa.Integer,
                  sa.ForeignKey("document_matches.id"), nullable=False),
        sa.Column("action", approval_action, nullable=False),
        sa.Column("approved_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("notes", sa.String(1000), nullable=True),
    )
    op.create_index("ix_approvals_document_match_id", "approvals", ["document_match_id"])
    op.create_index("ix_approvals_approved_at", "approvals", ["approved_at"])

    # ----- event_log -----
    op.create_table(
        "event_log",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.Integer, nullable=False),
        sa.Column("actor_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("payload", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index("ix_event_log_event_type", "event_log", ["event_type"])
    op.create_index("ix_event_log_entity_id", "event_log", ["entity_id"])
    op.create_index("ix_event_log_occurred_at", "event_log", ["occurred_at"])


def downgrade() -> None:
    op.drop_table("event_log")
    op.drop_table("approvals")
    op.drop_table("document_matches")
    op.drop_table("document_line_items")
    op.drop_table("documents")
    op.drop_table("document_type_fields")
    op.drop_table("document_types")
    op.drop_table("vendors")

    bind = op.get_bind()
    for enum_name in (
        "approval_action", "match_type", "document_status",
        "field_data_type", "document_type_kind",
    ):
        sa.Enum(name=enum_name).drop(bind, checkfirst=True)
