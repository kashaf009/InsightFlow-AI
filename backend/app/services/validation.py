"""Deterministic validation of confirmed mappings against a stored version.

Only persisted facts are reported: the confirmed mapping, the Arrow schema of
the latest immutable Parquet artifact, and its stored row count. Nothing is
inferred about business meaning and no value is fabricated.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import pyarrow as pa

from ..schemas.mapping import ConfirmedMapping
from ..schemas.validation import (
    DatasetValidationResponse,
    ValidationCheck,
    ValidationCheckStatus,
)

_NUMERIC_FIELDS: Final[tuple[str, ...]] = ("revenue", "quantity", "unit_price")


def build_validation(
    *,
    dataset_id: UUID,
    version_id: UUID | None,
    version: int | None,
    version_kind: str | None,
    row_count: int | None,
    mapping: ConfirmedMapping,
    mapping_confirmed: bool,
    column_types: dict[str, pa.DataType] | None,
) -> DatasetValidationResponse:
    """Return the ordered, deterministic validation checks for one version."""

    mapped = {
        field: value
        for field, value in mapping.model_dump(mode="json").items()
        if isinstance(value, str) and value
    }
    missing_required = _missing_required_fields(mapping)
    optional_unmapped = [
        field
        for field in ("order_id", "product", "category", "region")
        if mapping.model_dump(mode="json").get(field) is None
    ]

    checks = [
        _mapping_check(missing_required, optional_unmapped),
        _presence_check(mapped, column_types),
        _type_check(mapped, column_types),
        _row_check(row_count),
        _artifact_check(column_types),
    ]
    status = "ready" if all(check.status == "passed" for check in checks) else "action_required"
    return DatasetValidationResponse(
        dataset_id=dataset_id,
        status=status,
        version_id=version_id,
        version=version,
        version_kind=version_kind,
        row_count=row_count,
        mapping_confirmed=mapping_confirmed,
        checks=checks,
        checked_at=datetime.now(UTC),
    )


def _missing_required_fields(mapping: ConfirmedMapping) -> list[str]:
    missing: list[str] = []
    if mapping.date is None:
        missing.append("date")
    if mapping.revenue is None and not (mapping.quantity and mapping.unit_price):
        missing.append("revenue (or quantity and unit price)")
    return missing


def _check(
    key: str,
    title: str,
    passed: bool,
    passed_summary: str,
    failed_summary: str,
    *,
    details: list[str] | None = None,
) -> ValidationCheck:
    status: ValidationCheckStatus = "passed" if passed else "action_required"
    return ValidationCheck(
        key=key,
        title=title,
        status=status,
        summary=passed_summary if passed else failed_summary,
        details=details or [],
    )


def _mapping_check(missing_required: list[str], optional_unmapped: list[str]) -> ValidationCheck:
    details: list[str] = []
    if missing_required:
        details.append("Missing required: " + ", ".join(missing_required) + ".")
    if optional_unmapped:
        details.append("Optional fields not mapped: " + ", ".join(optional_unmapped) + ".")
    return _check(
        "required_mapping",
        "Required schema mapping",
        not missing_required,
        "Every field required for revenue analysis is confirmed.",
        "Confirm the required mapping fields before analysis can start.",
        details=details,
    )


def _presence_check(
    mapped: dict[str, str], column_types: dict[str, pa.DataType] | None
) -> ValidationCheck:
    if not mapped:
        return _check(
            "mapped_columns_present",
            "Mapped columns in the latest version",
            False,
            "Every mapped column exists in the latest version.",
            "No column mapping has been confirmed for this dataset.",
            details=["Confirm a column mapping first."],
        )
    if column_types is None:
        return _check(
            "mapped_columns_present",
            "Mapped columns in the latest version",
            False,
            "Every mapped column exists in the latest version.",
            "The latest version schema could not be read.",
            details=["The stored artifact is not readable, so column presence cannot be checked."],
        )
    missing = sorted({column for column in mapped.values() if column not in column_types})
    details = [f"Mapped column not found: {column}." for column in missing]
    return _check(
        "mapped_columns_present",
        "Mapped columns in the latest version",
        not missing,
        f"All {len(mapped)} mapped columns exist in the latest version.",
        "Some confirmed mapping fields point at columns that are not in the latest version.",
        details=details,
    )


def _type_check(
    mapped: dict[str, str], column_types: dict[str, pa.DataType] | None
) -> ValidationCheck:
    if not mapped or column_types is None:
        return _check(
            "column_types",
            "Analytical column types",
            False,
            "Mapped date and numeric columns have compatible types.",
            "Types cannot be verified until a mapping and a readable artifact exist.",
        )
    mismatches: list[str] = []
    for field, column in mapped.items():
        dtype = column_types.get(column)
        if dtype is None:
            continue
        family = _family(dtype)
        if field == "date" and family not in {"date", "timestamp"}:
            mismatches.append(f"date ({column}) is {family}; parse it as a date.")
        elif field in _NUMERIC_FIELDS and family != "number":
            mismatches.append(f"{field} ({column}) is {family}; parse it as a number.")
        elif field == "order_id" and family not in {"string", "integer"}:
            mismatches.append(f"order_id ({column}) is {family}; keep it as text or an integer.")
    return _check(
        "column_types",
        "Analytical column types",
        not mismatches,
        "Mapped date and numeric columns have compatible types.",
        "Some mapped columns still need an explicit deterministic type conversion.",
        details=mismatches,
    )


def _row_check(row_count: int | None) -> ValidationCheck:
    has_rows = row_count is not None and row_count > 0
    return _check(
        "row_availability",
        "Rows available for analysis",
        has_rows,
        f"{row_count:,} rows are stored in the latest version.",
        "The latest version has no rows available for analysis.",
    )


def _artifact_check(column_types: dict[str, pa.DataType] | None) -> ValidationCheck:
    return _check(
        "version_artifact",
        "Stored version readiness",
        column_types is not None,
        "The latest immutable Parquet artifact is readable.",
        "The latest version artifact is not readable yet.",
    )


def _family(dtype: pa.DataType) -> str:
    if pa.types.is_date(dtype):
        return "date"
    if pa.types.is_timestamp(dtype):
        return "timestamp"
    if pa.types.is_integer(dtype):
        return "integer"
    if pa.types.is_floating(dtype) or pa.types.is_decimal(dtype):
        return "number"
    if pa.types.is_boolean(dtype):
        return "boolean"
    if pa.types.is_string(dtype) or pa.types.is_large_string(dtype):
        return "string"
    return str(dtype)
