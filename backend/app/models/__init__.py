"""Import all models so Alembic and SQLAlchemy see them on Base.metadata."""
from app.db.session import Base  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.animal import Animal, AnimalSex, AnimalStatus  # noqa: F401
from app.models.birth import Birth  # noqa: F401
from app.models.death import Death  # noqa: F401
from app.models.transaction import AnimalTransaction, TransactionDirection  # noqa: F401
from app.models.milking import Milking, Shift  # noqa: F401
from app.models.inventory import (  # noqa: F401
    InventoryItem,
    InventoryMovement,
    InventoryCategory,
    MovementDirection,
)
from app.models.import_job import ImportJob, ImportJobStatus, ImportJobType  # noqa: F401
from app.models.animal_history import AnimalHistory, ChangeSource  # noqa: F401
from app.models.animal_history_listener import register_listeners, change_context  # noqa: F401
from app.models.scanned_document import ScannedDocument  # noqa: F401
from app.models.vendor import Vendor, normalize_vendor_name  # noqa: F401
from app.models.document_type import (  # noqa: F401
    DocumentTypeDef,
    DocumentTypeField,
    DocumentTypeKind,
    FieldDataType,
)
from app.models.document import (  # noqa: F401
    Document,
    DocumentLineItem,
    DocumentMatch,
    Approval,
    EventLog,
    DocumentStatus,
    MatchType,
    ApprovalAction,
)

# Register SQLAlchemy event listeners exactly once on module import.
register_listeners()
