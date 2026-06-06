"""Seed script: creates a default owner user on first run if none exists,
plus a couple of starter document types so the AP workflow is exercisable
end-to-end without admin clicks."""
from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.user import User, UserRole
from app.models.document_type import (
    DocumentTypeDef, DocumentTypeField, DocumentTypeKind, FieldDataType,
)


def _seed_owner(db) -> None:
    existing = db.scalar(select(User).where(User.email == settings.DEFAULT_OWNER_EMAIL))
    if existing:
        print(f"Default owner already exists: {existing.email}")
        return
    user = User(
        email=settings.DEFAULT_OWNER_EMAIL,
        full_name="Farm Owner",
        hashed_password=hash_password(settings.DEFAULT_OWNER_PASSWORD),
        role=UserRole.OWNER,
        is_active=True,
    )
    db.add(user)
    db.commit()
    print(f"Created default owner user: {user.email}")


def _seed_doc_types(db) -> None:
    """Add a starter receipt/invoice pair so the AP baskets are exercisable."""
    starters = [
        {
            "code": "feed_delivery_receipt",
            "label": "Feed Delivery Receipt",
            "kind": DocumentTypeKind.DELIVERY_RECEIPT,
            "description": "Receipts for feed and supplement deliveries.",
            "fields": [
                ("delivery_date", FieldDataType.DATE,
                 ["date", "delivered on", "delivery date"]),
                ("lot_number", FieldDataType.STRING,
                 ["lot", "lot#", "batch", "lot number"]),
                ("received_by", FieldDataType.STRING,
                 ["received by", "signed by", "signature"]),
            ],
        },
        {
            "code": "vendor_invoice",
            "label": "Vendor Invoice",
            "kind": DocumentTypeKind.INVOICE,
            "description": "Invoices from feed, equipment, and supply vendors.",
            "fields": [
                ("invoice_date", FieldDataType.DATE,
                 ["date", "invoice date", "billed on"]),
                ("due_date", FieldDataType.DATE,
                 ["due", "due date", "payment due"]),
                ("invoice_number", FieldDataType.STRING,
                 ["invoice", "invoice no", "invoice number", "invoice #"]),
                ("po_number", FieldDataType.STRING,
                 ["po", "po#", "purchase order"]),
            ],
        },
    ]
    for s in starters:
        if db.scalar(select(DocumentTypeDef).where(DocumentTypeDef.code == s["code"])):
            continue
        dt = DocumentTypeDef(
            code=s["code"], label=s["label"], kind=s["kind"],
            description=s["description"], is_active=True,
        )
        for order, (name, dtype, syns) in enumerate(s["fields"]):
            dt.fields.append(DocumentTypeField(
                field_name=name, data_type=dtype,
                is_required=False, synonyms=syns, display_order=order,
            ))
        db.add(dt)
        print(f"Seeded document type: {s['code']}")
    db.commit()


def seed():
    if not settings.SEED_DEFAULT_OWNER:
        print("Seeding disabled.")
        return
    with SessionLocal() as db:
        _seed_owner(db)
        _seed_doc_types(db)


if __name__ == "__main__":
    seed()
