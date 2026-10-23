"""Typed contracts for deterministic column-mapping suggestions."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

CanonicalField = Literal[
    "date",
    "revenue",
    "quantity",
    "unit_price",
    "order_id",
    "product",
    "category",
    "region",
]
MappingConfidence = Literal["high", "medium", "low", "none"]


class ConfirmedMapping(BaseModel):
    """One explicit owner-confirmed mapping, with nulls kept visible."""

    model_config = ConfigDict(extra="forbid")

    date: str | None = None
    revenue: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    order_id: str | None = None
    product: str | None = None
    category: str | None = None
    region: str | None = None


class MappingColumn(BaseModel):
    """A source column available for mapping."""

    model_config = ConfigDict(extra="forbid")

    name: str
    position: int = Field(ge=1)
    inferred_type: str | None = None


class MappingSuggestion(BaseModel):
    """A deterministic suggestion that is not confirmation by itself."""

    model_config = ConfigDict(extra="forbid")

    field: CanonicalField
    suggested_column: str | None = None
    confidence: MappingConfidence
    reason: str


class ColumnMappingResponse(BaseModel):
    """Suggestions plus the separately persisted confirmed mapping."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    schema_version: str = "1.0"
    columns: list[MappingColumn]
    suggestions: list[MappingSuggestion]
    confirmed_mapping: ConfirmedMapping
    confirmed_at: datetime | None = None


class ConfirmMappingRequest(BaseModel):
    """Request body for an explicit mapping confirmation."""

    model_config = ConfigDict(extra="forbid")

    mapping: ConfirmedMapping
