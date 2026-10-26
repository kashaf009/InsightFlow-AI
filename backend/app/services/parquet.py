"""Deterministic materialization of validated CSV/XLSX uploads to Parquet.

The background run task should call :func:`materialize_to_parquet` with an
``UploadCandidate`` built from the bytes read through ``StorageAdapter.get``.
The function validates the candidate with the existing upload validator, reads
the selected XLSX worksheet in cached-values mode, and returns only derived
Parquet bytes. It never writes, replaces, or mutates the raw upload.
"""

from __future__ import annotations

import csv
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO, StringIO
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl import load_workbook

from ..config.settings import Settings
from ..core.errors import UploadValidationError
from ..schemas.uploads import UploadFormat, UploadValidationResult
from .file_validation import UploadCandidate, validate_upload


def _has_text(value: object) -> bool:
    return value is not None and str(value).strip() != ""


def _csv_rows(content: bytes, validation: UploadValidationResult) -> list[tuple[object, ...]]:
    """Read CSV values using the delimiter and row rules already validated."""

    text = content.decode("utf-8-sig")
    reader = csv.reader(
        StringIO(text, newline=""),
        delimiter=validation.delimiter or ",",
        strict=True,
    )
    rows: list[tuple[object, ...]] = [
        tuple(row) for row in reader if any(cell.strip() for cell in row)
    ]
    header = tuple(str(value).strip() for value in rows.pop(0))
    if header != validation.columns or len(rows) != validation.row_count:
        raise UploadValidationError(
            "MATERIALIZATION_DIMENSION_MISMATCH",
            "The uploaded file changed while it was being processed.",
            "Retry the upload so the original file can be processed again.",
        )
    if any(len(row) != validation.column_count for row in rows):
        raise UploadValidationError(
            "MATERIALIZATION_DIMENSION_MISMATCH",
            "The uploaded file changed while it was being processed.",
            "Retry the upload so the original file can be processed again.",
        )
    return rows


def _xlsx_rows(content: bytes, validation: UploadValidationResult) -> list[tuple[object, ...]]:
    """Read one worksheet with formulas resolved to their cached values."""

    workbook = load_workbook(
        BytesIO(content),
        read_only=True,
        data_only=True,
        keep_links=False,
    )
    try:
        worksheet = validation.worksheet
        if worksheet is None or worksheet not in workbook.sheetnames:
            raise UploadValidationError(
                "WORKSHEET_NOT_FOUND",
                "The selected worksheet was not found in the workbook.",
                "Choose one of the available worksheets, then retry.",
            )

        sheet = workbook[worksheet]
        rows: list[tuple[object, ...]] = []
        for raw_row in sheet.iter_rows(values_only=True):
            values = tuple(raw_row)
            if not any(_has_text(value) for value in values):
                continue
            row = values[: validation.column_count]
            row += (None,) * (validation.column_count - len(row))
            rows.append(row)

        if len(rows) < 1:
            raise UploadValidationError(
                "MATERIALIZATION_DIMENSION_MISMATCH",
                "The uploaded file changed while it was being processed.",
                "Retry the upload so the original file can be processed again.",
            )

        header = tuple(str(value).strip() if value is not None else "" for value in rows.pop(0))
        if header != validation.columns or len(rows) != validation.row_count:
            raise UploadValidationError(
                "MATERIALIZATION_DIMENSION_MISMATCH",
                "The uploaded file changed while it was being processed.",
                "Retry the upload so the original file can be processed again.",
            )
        return rows
    finally:
        workbook.close()


def _stable_cell_text(value: Any) -> str | None:
    """Serialize a mixed Excel cell to deterministic text without losing nulls."""

    if value is None:
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        return value.replace(tzinfo=None).isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _datetime_value(value: date | datetime) -> datetime:
    """Normalize Excel date values to one timezone-free timestamp type."""

    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    return datetime.combine(value, time.min)


def _column_array(values: list[object]) -> pa.Array:
    """Build a Parquet-safe array while preserving homogeneous Excel types.

    Excel permits a column to contain different cell types. PyArrow rejects
    combinations such as a number followed by ``unknown`` or a boolean followed
    by ``1``. Homogeneous columns retain their native type; genuinely mixed
    columns become deterministic text so ingestion succeeds and the profiler can
    report the mixed values as a data-quality anomaly later.
    """

    non_null = [value for value in values if value is not None]
    if not non_null:
        return pa.array([None] * len(values), type=pa.string())

    if all(isinstance(value, bool) for value in non_null):
        return pa.array(values, type=pa.bool_())

    if all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
        return pa.array(values, type=pa.int64())

    if all(
        isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)
        for value in non_null
    ):
        return pa.array(values, type=pa.float64())

    if all(isinstance(value, (date, datetime)) for value in non_null):
        normalized: list[datetime | None] = []
        for value in values:
            if value is None:
                normalized.append(None)
            elif isinstance(value, (date, datetime)):
                normalized.append(_datetime_value(value))
            else:
                normalized.append(None)
        return pa.array(normalized, type=pa.timestamp("us"))

    if all(isinstance(value, str) for value in non_null):
        return pa.array(values, type=pa.string())

    return pa.array([_stable_cell_text(value) for value in values], type=pa.string())


def _parquet_bytes(columns: tuple[str, ...], rows: list[tuple[object, ...]]) -> bytes:
    arrays = [_column_array([row[index] for row in rows]) for index in range(len(columns))]
    table = pa.Table.from_arrays(arrays, names=list(columns))
    output = BytesIO()
    pq.write_table(
        table,
        output,
        compression="snappy",
        data_page_version="1.0",
        row_group_size=len(rows),
        use_dictionary=False,
        write_statistics=True,
    )
    return output.getvalue()


def materialize_to_parquet(
    candidate: UploadCandidate,
    settings: Settings | None = None,
) -> bytes:
    """Validate and materialize one upload without changing its source bytes.

    The run task should construct ``candidate`` from the private raw object,
    persisted source filename/content type, and persisted worksheet selection,
    then store the returned bytes under a separate private derived key.
    """

    validation = validate_upload(candidate, settings)
    if validation.format == UploadFormat.CSV:
        rows = _csv_rows(candidate.content, validation)
    else:
        rows = _xlsx_rows(candidate.content, validation)
    return _parquet_bytes(validation.columns, rows)


def table_to_parquet(table: pa.Table) -> bytes:
    """Serialize an already-cleaned Arrow table with deterministic settings."""

    output = BytesIO()
    pq.write_table(
        table,
        output,
        compression="snappy",
        data_page_version="1.0",
        row_group_size=max(table.num_rows, 1),
        use_dictionary=False,
        write_statistics=True,
    )
    return output.getvalue()
