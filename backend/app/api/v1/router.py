"""Aggregate all v1 routers."""
from fastapi import APIRouter

from app.api.v1.endpoints import (
    animal_import, animals, auth, births, deaths, document_types, documents,
    events, inventory, milkings, ocr, transactions, vendors,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(animals.router)
api_router.include_router(animal_import.router)
api_router.include_router(births.router)
api_router.include_router(deaths.router)
api_router.include_router(transactions.router)
api_router.include_router(milkings.router)
api_router.include_router(inventory.router)
api_router.include_router(ocr.router)
api_router.include_router(vendors.router)
api_router.include_router(document_types.router)
api_router.include_router(documents.router)
api_router.include_router(events.router)
