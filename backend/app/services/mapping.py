"""Deterministic canonical-field mapping suggestions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from ..schemas.mapping import CanonicalField, ConfirmedMapping, MappingSuggestion

_CANONICAL_FIELDS: Final[tuple[CanonicalField, ...]] = (
    "date",
    "revenue",
    "quantity",
    "unit_price",
    "order_id",
    "product",
    "category",
    "region",
)

_ALIASES: Final[dict[CanonicalField, tuple[str, ...]]] = {
    "date": (
        "date",
        "order_date",
        "orderdate",
        "transaction_date",
        "sale_date",
        "closed_at",
        "created_at",
        "sold_at",
        "timestamp",
    ),
    "revenue": (
        "revenue",
        "sales",
        "sales_amount",
        "amount",
        "total",
        "total_sales",
        "net_sales",
        "gross_sales",
    ),
    "quantity": ("quantity", "qty", "units", "units_sold", "volume"),
    "unit_price": ("unit_price", "unitprice", "price", "sale_price", "selling_price"),
    "order_id": ("order_id", "orderid", "invoice_id", "transaction_id", "txn_id", "receipt_id"),
    "product": ("product", "product_name", "item", "item_name", "sku"),
    "category": ("category", "category_name", "segment", "department", "class"),
    "region": ("region", "territory", "market", "country", "state"),
}

_NORMALIZE_PATTERN = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class MappingCandidate:
    """A source column and optional profiler-inferred type."""

    name: str
    inferred_type: str | None = None


def suggest_mapping(columns: list[MappingCandidate]) -> list[MappingSuggestion]:
    """Return conservative alias/type suggestions without persisting anything."""

    suggestions: list[MappingSuggestion] = []
    for field in _CANONICAL_FIELDS:
        scored = _score_candidates(field, columns)
        if not scored:
            suggestions.append(
                MappingSuggestion(
                    field=field,
                    confidence="none",
                    reason="No deterministic alias or type match was found.",
                )
            )
            continue

        best_score = scored[0][0]
        best = [item for item in scored if item[0] == best_score]
        if len(best) != 1:
            suggestions.append(
                MappingSuggestion(
                    field=field,
                    confidence="none",
                    reason="Several source columns match this field; choose one explicitly.",
                )
            )
            continue

        _score, candidate, reason = best[0]
        confidence = "high" if best_score >= 100 else "medium" if best_score >= 60 else "low"
        suggestions.append(
            MappingSuggestion(
                field=field,
                suggested_column=candidate.name,
                confidence=confidence,
                reason=reason,
            )
        )

    return suggestions


def mapping_from_json(value: object) -> tuple[ConfirmedMapping, str, object | None]:
    """Read the versioned persistence envelope without trusting arbitrary JSON."""

    if not isinstance(value, dict):
        return ConfirmedMapping(), "1.0", None
    raw_mapping = value.get("mapping")
    if not isinstance(raw_mapping, dict):
        raw_mapping = {}
    try:
        mapping = ConfirmedMapping.model_validate(raw_mapping)
    except Exception:
        mapping = ConfirmedMapping()
    schema_version = value.get("schema_version")
    return (
        mapping,
        schema_version if isinstance(schema_version, str) else "1.0",
        value.get("confirmed_at"),
    )


def mapping_to_json(mapping: ConfirmedMapping, confirmed_at: str) -> dict[str, object]:
    """Build the stable database JSON envelope."""

    return {
        "schema_version": "1.0",
        "mapping": mapping.model_dump(mode="json"),
        "confirmed_at": confirmed_at,
    }


def _score_candidates(
    field: CanonicalField, columns: list[MappingCandidate]
) -> list[tuple[int, MappingCandidate, str]]:
    aliases = {_normalize(alias) for alias in _ALIASES[field]}
    scored: list[tuple[int, MappingCandidate, str]] = []
    for candidate in columns:
        normalized_name = _normalize(candidate.name)
        if normalized_name in aliases:
            scored.append(
                (
                    100,
                    candidate,
                    f"Exact alias match for the {field.replace('_', ' ')} field.",
                )
            )
            continue
        if any(alias in normalized_name for alias in aliases if len(alias) >= 5):
            scored.append(
                (
                    60,
                    candidate,
                    f"The column name contains a known {field.replace('_', ' ')} alias.",
                )
            )
            continue
        if field == "date" and candidate.inferred_type == "date":
            scored.append((25, candidate, "The profile inferred a date type for this column."))
    return scored


def _normalize(value: str) -> str:
    return _NORMALIZE_PATTERN.sub("_", value.strip().lower()).strip("_")
