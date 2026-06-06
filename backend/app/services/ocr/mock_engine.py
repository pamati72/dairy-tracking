"""Mock OCR engine.

Returns plausible synthetic data so the full UX (preview, confidence flags,
auto-fill) can be exercised without any real OCR. Useful for local development,
testing, and demos.

Some fields are randomly assigned LOW confidence so the user can see how the
"please confirm" flow behaves.
"""
from __future__ import annotations

import hashlib
import random
from datetime import date, timedelta

from app.services.ocr import (
    DOCUMENT_FIELDS, DocumentType, ExtractionResult, FieldExtraction, OCREngine,
    register_engine,
)


def _seed_from_content(content: bytes) -> random.Random:
    """Deterministic results per-file so the same upload returns the same data."""
    seed = int(hashlib.sha256(content).hexdigest()[:8], 16)
    return random.Random(seed)


def _conf(rng: random.Random, low_chance: float = 0.25) -> float:
    """Return a confidence score, sometimes deliberately low to test the UI."""
    if rng.random() < low_chance:
        return round(rng.uniform(0.55, 0.78), 3)
    return round(rng.uniform(0.85, 0.99), 3)


class MockOCREngine(OCREngine):
    name = "mock"

    def extract(self, content: bytes, content_type: str, document_type: DocumentType) -> ExtractionResult:
        rng = _seed_from_content(content)
        fields = self._fields_for_type(rng, document_type)
        confidences = [f.confidence for f in fields]
        overall = sum(confidences) / len(confidences) if confidences else 0.0
        return ExtractionResult(
            document_type=document_type,
            fields=fields,
            raw_text=self._fake_raw_text(document_type),
            engine_name=self.name,
            overall_confidence=overall,
            warnings=["This is mock OCR data — switch the OCR_ENGINE setting for real extraction."],
        )

    def _fields_for_type(self, rng: random.Random, doc_type: DocumentType) -> list[FieldExtraction]:
        builders = {
            DocumentType.ANIMAL: self._build_animal,
            DocumentType.BIRTH: self._build_birth,
            DocumentType.DEATH: self._build_death,
            DocumentType.TRANSACTION: self._build_transaction,
            DocumentType.MILKING: self._build_milking,
            DocumentType.INVENTORY_DELIVERY: self._build_inventory_delivery,
            DocumentType.INVENTORY_ITEM: self._build_inventory_item,
        }
        return builders[doc_type](rng)

    # ----- Per-doc-type generators (plausible, not random garbage) -----

    def _build_animal(self, rng: random.Random) -> list[FieldExtraction]:
        tag = f"OCR-{rng.randint(100, 999)}"
        breed = rng.choice(["Holstein", "Jersey", "Angus", "Guernsey"])
        dob = (date.today() - timedelta(days=rng.randint(365, 365 * 6))).isoformat()
        return [
            FieldExtraction("tag_number", tag, _conf(rng, 0.05), raw_text=tag),
            FieldExtraction("sex", "female", _conf(rng), raw_text="F"),
            FieldExtraction("breed", breed, _conf(rng), raw_text=breed),
            FieldExtraction("date_of_birth", dob, _conf(rng), raw_text=dob),
            FieldExtraction("status", "active", _conf(rng)),
        ]

    def _build_birth(self, rng: random.Random) -> list[FieldExtraction]:
        return [
            FieldExtraction("calf_tag_number", f"C-{rng.randint(100, 999)}", _conf(rng)),
            FieldExtraction("calf_sex", rng.choice(["female", "male"]), _conf(rng)),
            FieldExtraction("calf_breed", "Holstein", _conf(rng)),
            FieldExtraction("dam_tag_number", f"A{rng.randint(1, 200):03d}", _conf(rng)),
            FieldExtraction("birth_date", date.today().isoformat(), _conf(rng)),
            FieldExtraction("alive_at_birth", True, _conf(rng)),
        ]

    def _build_death(self, rng: random.Random) -> list[FieldExtraction]:
        return [
            FieldExtraction("animal_tag_number", f"A{rng.randint(1, 200):03d}", _conf(rng)),
            FieldExtraction("death_date", date.today().isoformat(), _conf(rng)),
            FieldExtraction("disposition", rng.choice(["natural", "culled", "accident"]), _conf(rng)),
            FieldExtraction("cause", rng.choice(["Mastitis", "Injury", "Old age"]), _conf(rng, 0.5)),
        ]

    def _build_transaction(self, rng: random.Random) -> list[FieldExtraction]:
        direction = rng.choice(["sale", "purchase"])
        return [
            FieldExtraction("animal_tag_number", f"A{rng.randint(1, 200):03d}", _conf(rng)),
            FieldExtraction("direction", direction, _conf(rng)),
            FieldExtraction("transaction_date", date.today().isoformat(), _conf(rng)),
            FieldExtraction("counterparty",
                            rng.choice(["Smith Farms", "Green Valley Co", "Anderson Cattle"]),
                            _conf(rng, 0.4)),
            FieldExtraction("price", float(rng.randint(800, 2500)), _conf(rng)),
        ]

    def _build_milking(self, rng: random.Random) -> list[FieldExtraction]:
        return [
            FieldExtraction("animal_tag_number", f"A{rng.randint(1, 200):03d}", _conf(rng, 0.4)),
            FieldExtraction("milking_date", date.today().isoformat(), _conf(rng)),
            FieldExtraction("shift", rng.choice(["morning", "midday", "evening"]), _conf(rng)),
            FieldExtraction("volume_liters", round(rng.uniform(15.0, 40.0), 2), _conf(rng)),
            FieldExtraction("fat_pct", round(rng.uniform(3.2, 4.5), 2), _conf(rng, 0.5)),
        ]

    def _build_inventory_delivery(self, rng: random.Random) -> list[FieldExtraction]:
        item = rng.choice([
            ("Alfalfa Hay", "kg"),
            ("Dairy Feed Concentrate", "kg"),
            ("Mineral Supplement", "bag"),
            ("Antibiotic Mastitis", "dose"),
        ])
        return [
            FieldExtraction("item_name", item[0], _conf(rng)),
            FieldExtraction("unit", item[1], _conf(rng)),
            FieldExtraction("quantity", float(rng.randint(50, 1000)), _conf(rng)),
            FieldExtraction("unit_cost", round(rng.uniform(0.50, 25.0), 2), _conf(rng)),
            FieldExtraction("movement_date", date.today().isoformat(), _conf(rng)),
            FieldExtraction("source_or_destination",
                            rng.choice(["FeedCo Supplies", "Rural King", "Valley Vet"]),
                            _conf(rng, 0.4)),
            FieldExtraction("reference", f"INV-{rng.randint(10000, 99999)}", _conf(rng, 0.5)),
        ]

    def _build_inventory_item(self, rng: random.Random) -> list[FieldExtraction]:
        item = rng.choice([("Hay", "feed", "kg"), ("Vitamins", "medicine", "dose")])
        return [
            FieldExtraction("name", item[0], _conf(rng)),
            FieldExtraction("category", item[1], _conf(rng)),
            FieldExtraction("unit", item[2], _conf(rng)),
        ]

    def _fake_raw_text(self, doc_type: DocumentType) -> str:
        sample = {
            DocumentType.INVENTORY_DELIVERY:
                "DELIVERY RECEIPT\n"
                "FeedCo Supplies — Invoice #INV-12345\n"
                "Item: Alfalfa Hay\n"
                "Qty: 500 kg @ $0.85/kg\n"
                "Date: today\n"
                "Total: $425.00",
            DocumentType.ANIMAL:
                "Animal Registration\nTag: OCR-123\nSex: F\nBreed: Holstein\nDOB: 2022-03-15",
        }
        return sample.get(doc_type, f"[Mock OCR text for {doc_type.value}]")


register_engine(MockOCREngine())
