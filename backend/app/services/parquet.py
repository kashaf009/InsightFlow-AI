"""Deterministic materialization of validated CSV/XLSX uploads to Parquet.

The background run task should call :func:`materialize_to_parquet` with an
``UploadCandidate`` built from the bytes read through ``StorageAdapter.get``.
The function validates the candidate with the existing upload validator, reads
the selected XLSX worksheet in cached-values mode, and returns only derived
Parquet bytes. It never writes, replaces, or mutates the raw upload.
"""

from __future__ import annotations

import csv
from io import BytesIO, StringIO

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
    rows = [tuple(row) for row in reader if any(cell.strip() for cell in row)]
    header = tuple(value.strip() for value in rows.pop(0))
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


def _parquet_bytes(columns: tuple[str, ...], rows: list[tuple[object, ...]]) -> bytes:
    arrays = [pa.array([row[index] for row in rows]) for index in range(len(columns))]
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
