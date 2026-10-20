"""Deterministic validation for CSV and XLSX upload candidates."""

import csv
import re
from dataclasses import dataclass
from io import StringIO

from ..config.settings import Settings, get_settings
from ..core.errors import UploadValidationError
from ..schemas.uploads import (
    UploadCheck,
    UploadCheckStatus,
    UploadFormat,
    UploadValidationResult,
)
from .excel_hardening import inspect_xlsx
from .filename import sanitize_filename


@dataclass(frozen=True)
class UploadCandidate:
    """Untrusted upload data supplied by an API adapter or an offline test."""

    filename: str
    content_type: str | None
    content: bytes
    worksheet: str | None = None


_MIME_TYPES: dict[str, frozenset[str]] = {
    ".csv": frozenset({"text/csv", "text/plain", "application/csv", "application/vnd.ms-excel"}),
    ".xlsx": frozenset({"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}),
}
_DELIMITERS = (",", ";", "\t", "|")
_PATH_SEPARATOR = re.compile(r"[\\/]")


def _extension_for(filename: str | None) -> str:
    basename = _PATH_SEPARATOR.split(filename or "")[-1]
    if "." not in basename or basename.endswith("."):
        return ""
    return f".{basename.rsplit('.', 1)[1].lower()}"


def _raise_extension_error(extension: str) -> None:
    if extension in {".xlsm", ".xltm", ".xlam"}:
        raise UploadValidationError(
            "MACRO_ENABLED_WORKBOOK",
            "Macro-enabled Excel workbooks are not supported.",
            "Save the workbook as a macro-free .xlsx file, then retry.",
        )
    raise UploadValidationError(
        "UNSUPPORTED_FILE_TYPE",
        "Only CSV and XLSX files are supported.",
        "Choose a .csv or macro-free .xlsx file, then retry.",
    )


def _normalized_mime(content_type: str | None) -> str:
    return (content_type or "").split(";", 1)[0].strip().lower()


def _check_mime(extension: str, content_type: str | None) -> str:
    normalized = _normalized_mime(content_type)
    if normalized not in _MIME_TYPES[extension]:
        raise UploadValidationError(
            "MIME_TYPE_MISMATCH",
            "The file type does not match its declared MIME type.",
            "Choose the original CSV/XLSX file and upload it again.",
        )
    return normalized


def _validate_csv_columns(header: list[str]) -> tuple[str, ...]:
    columns = tuple(value.strip() for value in header)
    if not columns or any(not column for column in columns):
        raise UploadValidationError(
            "INVALID_HEADER",
            "The CSV must have a non-empty header row.",
            "Add a name to every header column, then upload the file again.",
        )
    folded = [column.casefold() for column in columns]
    if len(set(folded)) != len(folded):
        raise UploadValidationError(
            "DUPLICATE_COLUMNS",
            "The CSV contains duplicate column names.",
            "Rename duplicate columns so every column has a unique name, then retry.",
        )
    return columns


def _detect_delimiter(text: str) -> str | None:
    sample_lines = [line for line in text.splitlines() if line.strip()][:20]
    sample = "\n".join(sample_lines)
    scores: dict[str, int] = {}
    parse_error = False
    for delimiter in _DELIMITERS:
        try:
            parsed_rows = list(csv.reader(StringIO(sample), delimiter=delimiter, strict=True))
            rows = [row for row in parsed_rows if any(cell.strip() for cell in row)]
            widths = [len(row) for row in rows]
            if not widths:
                scores[delimiter] = 0
                continue
            width, width_count = max(
                ((candidate, widths.count(candidate)) for candidate in set(widths)),
                key=lambda item: item[1],
            )
            scores[delimiter] = (
                sum(max(len(row) - 1, 0) for row in rows)
                if width > 1 and width_count == len(widths)
                else 0
            )
        except csv.Error:
            scores[delimiter] = 0
            parse_error = True

    highest = max(scores.values(), default=0)
    if highest == 0:
        if parse_error:
            raise UploadValidationError(
                "MALFORMED_CSV",
                "The CSV contains malformed quoted or delimited rows.",
                "Open the file in a spreadsheet app, save it as CSV, and retry.",
            )
        return None
    winners = tuple(delimiter for delimiter, score in scores.items() if score == highest)
    if len(winners) != 1:
        raise UploadValidationError(
            "AMBIGUOUS_DELIMITER",
            "The CSV uses more than one possible delimiter.",
            "Use one consistent delimiter throughout the file, then retry.",
        )
    return winners[0]


def _inspect_csv(
    content: bytes,
    max_rows: int,
) -> tuple[int, int, tuple[str, ...], str | None, tuple[UploadCheck, ...]]:
    if content.startswith(b"PK\x03\x04"):
        raise UploadValidationError(
            "FILE_SIGNATURE_MISMATCH",
            "The file is not a CSV even though it has a .csv extension.",
            "Export the table as CSV and upload it again.",
        )
    if b"\x00" in content:
        raise UploadValidationError(
            "FILE_SIGNATURE_MISMATCH",
            "The file contains binary content and is not a CSV.",
            "Export the table as UTF-8 CSV and upload it again.",
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UploadValidationError(
            "INVALID_ENCODING",
            "The CSV is not valid UTF-8 text.",
            "Save the file as UTF-8 CSV, then upload it again.",
        ) from exc

    if not text.strip():
        raise UploadValidationError(
            "EMPTY_FILE",
            "The uploaded file is empty.",
            "Choose a CSV with a header and at least one data row, then retry.",
        )

    delimiter = _detect_delimiter(text)
    rows: list[list[str]] = []
    try:
        reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter or ",", strict=True)
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            rows.append(row)
            if len(rows) > max_rows + 1:
                raise UploadValidationError(
                    "ROW_LIMIT_EXCEEDED",
                    "The CSV contains too many data rows.",
                    "Upload a file with fewer rows, then retry.",
                )
    except UploadValidationError:
        raise
    except csv.Error as exc:
        raise UploadValidationError(
            "MALFORMED_CSV",
            "The CSV contains malformed quoted or delimited rows.",
            "Open the file in a spreadsheet app, save it as CSV, and retry.",
        ) from exc

    if len(rows) < 2:
        raise UploadValidationError(
            "EMPTY_DATASET",
            "The CSV does not contain a header and data row.",
            "Add at least one data row below the header, then upload the file again.",
        )

    columns = _validate_csv_columns(rows[0])
    if any(len(row) != len(columns) for row in rows[1:]):
        raise UploadValidationError(
            "MALFORMED_ROWS",
            "One or more CSV rows do not match the header columns.",
            "Align every row to the header columns, then upload the file again.",
        )

    checks = (
        UploadCheck(
            name="signature", status=UploadCheckStatus.PASSED, detail="Valid UTF-8 CSV text."
        ),
        UploadCheck(
            name="encoding", status=UploadCheckStatus.PASSED, detail="UTF-8 encoding detected."
        ),
        UploadCheck(
            name="delimiter",
            status=UploadCheckStatus.PASSED,
            detail=(
                f"Detected delimiter {delimiter!r}."
                if delimiter
                else "Single-column CSV; no delimiter was required."
            ),
        ),
        UploadCheck(
            name="parseability",
            status=UploadCheckStatus.PASSED,
            detail="All non-empty rows are parseable.",
        ),
    )
    return len(rows) - 1, len(columns), columns, delimiter, checks


def validate_upload(
    candidate: UploadCandidate,
    settings: Settings | None = None,
) -> UploadValidationResult:
    """Validate one upload without modifying or persisting its original bytes."""

    active_settings = settings or get_settings()
    extension = _extension_for(candidate.filename)
    if extension not in _MIME_TYPES:
        _raise_extension_error(extension)

    if not candidate.content:
        raise UploadValidationError(
            "EMPTY_FILE",
            "The uploaded file is empty.",
            "Choose a CSV or XLSX with a header and data, then retry.",
        )
    if len(candidate.content) > active_settings.max_upload_bytes:
        raise UploadValidationError(
            "FILE_TOO_LARGE",
            "The uploaded file is larger than the allowed size.",
            f"Upload a file smaller than {active_settings.max_upload_mb} MB, then retry.",
        )

    content_type = _check_mime(extension, candidate.content_type)
    safe_filename = sanitize_filename(candidate.filename, extension)
    common_checks = (
        UploadCheck(
            name="filename", status=UploadCheckStatus.PASSED, detail="Filename sanitized safely."
        ),
        UploadCheck(
            name="extension",
            status=UploadCheckStatus.PASSED,
            detail=f"Accepted {extension} extension.",
        ),
        UploadCheck(
            name="mime_type",
            status=UploadCheckStatus.PASSED,
            detail=f"Accepted MIME type {content_type}.",
        ),
        UploadCheck(
            name="size",
            status=UploadCheckStatus.PASSED,
            detail="File size is within the configured limit.",
        ),
    )

    if extension == ".csv":
        row_count, column_count, columns, delimiter, checks = _inspect_csv(
            candidate.content,
            active_settings.max_rows,
        )
        return UploadValidationResult(
            filename=safe_filename,
            format=UploadFormat.CSV,
            content_type=content_type,
            size_bytes=len(candidate.content),
            row_count=row_count,
            column_count=column_count,
            columns=columns,
            encoding="utf-8",
            delimiter=delimiter,
            checks=common_checks + checks,
        )

    inspection = inspect_xlsx(
        candidate.content,
        candidate.worksheet,
        active_settings.max_rows,
        active_settings.max_columns,
        active_settings.max_uncompressed_xlsx_bytes,
    )
    return UploadValidationResult(
        filename=safe_filename,
        format=UploadFormat.XLSX,
        content_type=content_type,
        size_bytes=len(candidate.content),
        row_count=inspection.row_count,
        column_count=inspection.column_count,
        columns=inspection.columns,
        encoding="xlsx-values",
        worksheet=inspection.worksheet,
        available_worksheets=inspection.available_worksheets,
        checks=common_checks + inspection.checks,
    )
