"""Deterministic ingestion for tabular files and text documents.

The orchestrator uses this module to turn any supported upload into a private
Parquet artifact. CSV/XLSX keep the existing validator and materializer. JSON is
converted to an Arrow table. PDF/TXT/Markdown are stored as a two-column
document table (line number, text) so the rest of the pipeline can profile and
report on them without pretending they are revenue tables.
"""

from __future__ import annotations

import json
import re
import zlib
from dataclasses import dataclass, field
from typing import Any

import pyarrow as pa

from ..config.settings import Settings
from ..core.errors import UploadValidationError
from .file_validation import UploadCandidate, validate_upload
from .parquet import materialize_to_parquet, table_to_parquet

TABULAR_EXTENSIONS = frozenset({".csv", ".xlsx"})
DOCUMENT_EXTENSIONS = frozenset({".pdf", ".txt", ".md", ".markdown"})
JSON_EXTENSIONS = frozenset({".json", ".ndjson", ".jsonl"})
SUPPORTED_EXTENSIONS = TABULAR_EXTENSIONS | DOCUMENT_EXTENSIONS | JSON_EXTENSIONS

_EXTENSION_PATTERN = re.compile(r"(\.[A-Za-z0-9]+)$")
_MAX_DOCUMENT_CHARS = 2_000_000


@dataclass(frozen=True)
class IngestResult:
    """One validated upload materialized as Parquet plus safe metadata."""

    kind: str
    parquet_bytes: bytes
    row_count: int
    column_count: int
    columns: tuple[str, ...]
    schema_json: dict[str, Any]
    text: str | None = None
    notes: list[str] = field(default_factory=list)


def extension_for(filename: str | None) -> str:
    match = _EXTENSION_PATTERN.search((filename or "").strip())
    return match.group(1).lower() if match else ""


def ingest_upload(
    *,
    filename: str,
    content_type: str | None,
    content: bytes,
    settings: Settings,
    worksheet: str | None = None,
) -> IngestResult:
    """Validate and materialize one upload without modifying the original bytes."""

    extension = extension_for(filename)
    if extension not in SUPPORTED_EXTENSIONS:
        raise UploadValidationError(
            "UNSUPPORTED_FILE_TYPE",
            "This file type is not supported.",
            "Upload a CSV, Excel, JSON, PDF, TXT, or Markdown file, then retry.",
        )
    if not content:
        raise UploadValidationError(
            "EMPTY_FILE",
            "The uploaded file is empty.",
            "Choose a file with content, then retry.",
        )
    if len(content) > settings.max_upload_bytes:
        raise UploadValidationError(
            "FILE_TOO_LARGE",
            "The uploaded file is larger than the allowed size.",
            f"Upload a file smaller than {settings.max_upload_mb} MB, then retry.",
        )

    if extension in TABULAR_EXTENSIONS:
        validation = validate_upload(
            UploadCandidate(
                filename=filename,
                content_type=content_type,
                content=content,
                worksheet=worksheet,
            ),
            settings,
        )
        parquet_bytes = materialize_to_parquet(
            UploadCandidate(
                filename=filename,
                content_type=content_type,
                content=content,
                worksheet=worksheet,
            ),
            settings,
        )
        return IngestResult(
            kind="tabular",
            parquet_bytes=parquet_bytes,
            row_count=validation.row_count,
            column_count=validation.column_count,
            columns=validation.columns,
            schema_json={
                "kind": "tabular",
                "format": validation.format.value,
                "content_type": validation.content_type,
                "encoding": validation.encoding,
                "delimiter": validation.delimiter,
                "worksheet": validation.worksheet,
                "available_worksheets": list(validation.available_worksheets),
            },
        )

    if extension in JSON_EXTENSIONS:
        table = _json_table(content)
        return IngestResult(
            kind="tabular",
            parquet_bytes=table_to_parquet(table),
            row_count=table.num_rows,
            column_count=table.num_columns,
            columns=tuple(table.column_names),
            schema_json={"kind": "tabular", "format": "json", "content_type": "application/json"},
        )

    text = _document_text(extension, content)
    table = _document_table(text)
    return IngestResult(
        kind="document",
        parquet_bytes=table_to_parquet(table),
        row_count=table.num_rows,
        column_count=table.num_columns,
        columns=tuple(table.column_names),
        schema_json={
            "kind": "document",
            "format": extension.removeprefix("."),
            "content_type": content_type or "text/plain",
        },
        text=text,
        notes=["Document text was extracted and stored; it is not a revenue table."],
    )


def _json_table(content: bytes) -> pa.Table:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UploadValidationError(
            "INVALID_ENCODING",
            "The JSON file is not valid UTF-8 text.",
            "Save the file as UTF-8 JSON, then upload it again.",
        ) from exc

    rows: list[dict[str, Any]]
    try:
        payload = json.loads(text)
        rows = _rows_from_json(payload)
    except json.JSONDecodeError:
        rows = []
        for line in text.splitlines():
            stripped = line.strip().rstrip(",")
            if not stripped or stripped in {"[", "]"}:
                continue
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise UploadValidationError(
                    "MALFORMED_JSON",
                    "The JSON file could not be parsed.",
                    "Upload a JSON array of objects or one JSON object per line, then retry.",
                ) from exc
            if isinstance(value, dict):
                rows.append(value)
        if not rows:
            raise UploadValidationError(
                "MALFORMED_JSON",
                "The JSON file could not be parsed.",
                "Upload a JSON array of objects or one JSON object per line, then retry.",
            )

    if not rows:
        raise UploadValidationError(
            "EMPTY_DATASET",
            "The JSON file does not contain any records.",
            "Add at least one object to the JSON file, then upload it again.",
        )

    columns: list[str] = []
    for row in rows:
        for key in row:
            name = str(key)
            if name not in columns:
                columns.append(name)
    if not columns:
        raise UploadValidationError(
            "EMPTY_DATASET",
            "The JSON file does not contain any fields.",
            "Upload JSON objects with named fields, then retry.",
        )

    normalized_rows = [{column: _json_cell(row.get(column)) for column in columns} for row in rows]
    try:
        return pa.Table.from_pylist(normalized_rows)
    except (pa.ArrowException, TypeError, ValueError) as exc:
        raise UploadValidationError(
            "MALFORMED_JSON",
            "The JSON records do not share a consistent structure.",
            "Use one object per record with simple field values, then retry.",
        ) from exc


def _rows_from_json(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("data", "rows", "records", "items", "results"):
            candidate = payload.get(key)
            if isinstance(candidate, list) and all(isinstance(item, dict) for item in candidate):
                return candidate
        return [payload]
    return []


def _json_cell(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _document_text(extension: str, content: bytes) -> str:
    if extension == ".pdf":
        text = _pdf_text(content)
    else:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1", errors="replace")
    text = text.replace("\x00", "").strip()
    if not text:
        raise UploadValidationError(
            "EMPTY_DOCUMENT",
            "No readable text could be extracted from this document.",
            "Upload a text-based PDF or a plain-text file, then retry.",
        )
    return text[:_MAX_DOCUMENT_CHARS]


def _document_table(text: str) -> pa.Table:
    lines = text.splitlines() or [text]
    rows = [{"line_number": index, "text": line} for index, line in enumerate(lines, start=1)]
    return pa.Table.from_pylist(rows)


def _pdf_text(content: bytes) -> str:
    """Extract text operators from uncompressed or Flate-compressed PDF streams."""

    pieces: list[str] = []
    for stream in _pdf_streams(content):
        decoded = stream.decode("latin-1", errors="ignore")
        for block in re.findall(r"BT(.*?)ET", decoded, flags=re.DOTALL):
            pieces.extend(_pdf_block_text(block))
    return "\n".join(piece for piece in pieces if piece.strip())


def _pdf_streams(content: bytes) -> list[bytes]:
    streams: list[bytes] = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", content, flags=re.DOTALL):
        raw = match.group(1)
        try:
            streams.append(zlib.decompress(raw))
            continue
        except zlib.error:
            pass
        try:
            streams.append(zlib.decompress(raw, -zlib.MAX_WBITS))
        except zlib.error:
            streams.append(raw)
    return streams


def _pdf_block_text(block: str) -> list[str]:
    output: list[str] = []
    buffer: list[str] = []
    for match in re.finditer(
        r"\((?:\\.|[^\\()])*\)\s*Tj|\[(?:[^\[\]]|\\.)*\]\s*TJ|<([0-9A-Fa-f\s]+)>\s*Tj|T\*|Td|TD|'|\"",
        block,
    ):
        token = match.group(0)
        if token.endswith("Tj"):
            raw = token[: token.rfind("Tj")].strip()
            if raw.startswith("("):
                buffer.append(_pdf_literal(raw[1:-1]))
            elif raw.startswith("<"):
                buffer.append(_pdf_hex(raw[1:-1]))
        elif token.endswith("TJ"):
            array = token[: token.rfind("TJ")].strip()
            for literal in re.findall(r"\((?:\\.|[^\\()])*\)", array):
                buffer.append(_pdf_literal(literal[1:-1]))
            for hexadecimal in re.findall(r"<([0-9A-Fa-f\s]+)>", array):
                buffer.append(_pdf_hex(hexadecimal))
        elif token.endswith("'"):
            output.append("".join(buffer))
            buffer = []
            literal = token[: token.rfind("'")].strip()
            if literal.startswith("("):
                buffer.append(_pdf_literal(literal[1:-1]))
        else:
            output.append("".join(buffer))
            buffer = []
    output.append("".join(buffer))
    return output


def _pdf_literal(raw: str) -> str:
    text = re.sub(
        r"\\([nrtbf()\\])",
        lambda match: {
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "b": "\b",
            "f": "\f",
            "(": "(",
            ")": ")",
            "\\": "\\",
        }[match.group(1)],
        raw,
    )
    text = re.sub(r"\\([0-7]{1,3})", lambda match: chr(int(match.group(1), 8)), text)
    return text


def _pdf_hex(raw: str) -> str:
    compact = re.sub(r"\s+", "", raw)
    if len(compact) % 2:
        compact += "0"
    try:
        data = bytes.fromhex(compact)
    except ValueError:
        return ""
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", errors="ignore")
    return data.decode("latin-1", errors="ignore")
