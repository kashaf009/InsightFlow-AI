"""Safe XLSX inspection before any dataset persistence occurs."""

import zlib
from dataclasses import dataclass
from io import BytesIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, LargeZipFile, ZipFile, is_zipfile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from ..core.errors import UploadValidationError
from ..schemas.uploads import UploadCheck, UploadCheckStatus


@dataclass(frozen=True)
class ExcelInspection:
    """The metadata needed by the later ingestion and storage phases."""

    worksheet: str
    available_worksheets: tuple[str, ...]
    row_count: int
    column_count: int
    columns: tuple[str, ...]
    checks: tuple[UploadCheck, ...]


def _cell_text(value: object) -> str:
    """Convert a header cell into stable, user-safe text."""

    if value is None:
        return ""
    return str(value).strip()


def _trim_row(values: tuple[object, ...]) -> tuple[object, ...]:
    """Ignore trailing empty cells while preserving meaningful empty cells."""

    trimmed = list(values)
    while trimmed and (trimmed[-1] is None or _cell_text(trimmed[-1]) == ""):
        trimmed.pop()
    return tuple(trimmed)


def _validate_columns(header: tuple[object, ...]) -> tuple[str, ...]:
    columns = tuple(_cell_text(value) for value in header)
    if not columns or any(not column for column in columns):
        raise UploadValidationError(
            "INVALID_HEADER",
            "The worksheet must have a non-empty header row.",
            "Add a name to every header column, then upload the file again.",
        )
    folded = [column.casefold() for column in columns]
    if len(set(folded)) != len(folded):
        raise UploadValidationError(
            "DUPLICATE_COLUMNS",
            "The worksheet contains duplicate column names.",
            "Rename duplicate columns so every column has a unique name, then retry.",
        )
    return columns


def _archive_checks(content: bytes, max_uncompressed_bytes: int) -> tuple[UploadCheck, ...]:
    if not is_zipfile(BytesIO(content)):
        raise UploadValidationError(
            "FILE_SIGNATURE_MISMATCH",
            "The file is not a valid XLSX workbook.",
            "Export the workbook as .xlsx and upload it again.",
        )

    try:
        with ZipFile(BytesIO(content)) as archive:
            infos = archive.infolist()
            uncompressed_size = sum(info.file_size for info in infos)
            if uncompressed_size > max_uncompressed_bytes:
                raise UploadValidationError(
                    "XLSX_UNCOMPRESSED_SIZE_EXCEEDED",
                    "The workbook expands beyond the safe processing limit.",
                    "Reduce the workbook size or upload a smaller worksheet.",
                )

            names = {info.filename for info in infos}
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise UploadValidationError(
                    "INVALID_XLSX_STRUCTURE",
                    "The file is a ZIP archive but not a valid XLSX workbook.",
                    "Export the workbook as .xlsx and upload it again.",
                )

            content_types = archive.read("[Content_Types].xml").lower()
            has_macro = any(name.lower().endswith("vbaproject.bin") for name in names)
            has_macro = has_macro or b"macroenabled" in content_types
            if has_macro:
                raise UploadValidationError(
                    "MACRO_ENABLED_WORKBOOK",
                    "Macro-enabled workbooks are not supported.",
                    "Save the workbook as a macro-free .xlsx file, then retry.",
                )
    except BadZipFile as exc:
        raise UploadValidationError(
            "FILE_SIGNATURE_MISMATCH",
            "The file is not a valid XLSX workbook.",
            "Export the workbook as .xlsx and upload it again.",
        ) from exc

    return (
        UploadCheck(
            name="signature", status=UploadCheckStatus.PASSED, detail="Valid XLSX ZIP signature."
        ),
        UploadCheck(
            name="xlsx_archive_size",
            status=UploadCheckStatus.PASSED,
            detail="Archive expansion is within the safe limit.",
        ),
        UploadCheck(
            name="macros", status=UploadCheckStatus.PASSED, detail="No macro payload was found."
        ),
    )


def inspect_xlsx(
    content: bytes,
    worksheet: str | None,
    max_rows: int,
    max_columns: int,
    max_uncompressed_bytes: int,
) -> ExcelInspection:
    """Validate an XLSX archive and inspect values from one worksheet.

    ``data_only=True`` is deliberate: formula expressions are never returned to
    callers as dataset values. Cached values, when present, are read instead.
    """

    workbook = None
    try:
        checks = list(_archive_checks(content, max_uncompressed_bytes))
        workbook = load_workbook(
            BytesIO(content),
            read_only=True,
            data_only=True,
            keep_links=False,
        )
        available: tuple[str, ...] = tuple(workbook.sheetnames)
        if not available:
            raise UploadValidationError(
                "EMPTY_WORKBOOK",
                "The workbook does not contain a worksheet.",
                "Add a worksheet with a header and data, then upload the file again.",
            )
        if worksheet is None and len(available) > 1:
            raise UploadValidationError(
                "WORKSHEET_REQUIRED",
                "This workbook contains more than one worksheet.",
                "Choose the worksheet that contains the table, then retry.",
                details={"available_worksheets": list(available)},
            )
        selected = worksheet if worksheet is not None else next(iter(available))
        if selected not in available:
            raise UploadValidationError(
                "WORKSHEET_NOT_FOUND",
                "The selected worksheet was not found in the workbook.",
                "Choose one of the available worksheets, then retry.",
                details={"available_worksheets": list(available)},
            )

        sheet = workbook[selected]
        rows: list[tuple[object, ...]] = []
        physical_rows = sheet.max_row or 0
        physical_columns = sheet.max_column or 0
        if physical_rows > max_rows + 1:
            raise UploadValidationError(
                "ROW_LIMIT_EXCEEDED",
                "The worksheet contains too many possible rows.",
                "Upload a worksheet with fewer rows, then retry.",
            )
        if physical_columns > max_columns:
            raise UploadValidationError(
                "COLUMN_LIMIT_EXCEEDED",
                "The worksheet contains too many columns.",
                "Upload a worksheet with fewer columns, then retry.",
            )

        for raw_row in sheet.iter_rows(values_only=True):
            raw_values = tuple(raw_row)
            if any(_cell_text(value) for value in raw_values):
                rows.append(raw_values)
                if len(rows) > max_rows + 1:
                    raise UploadValidationError(
                        "ROW_LIMIT_EXCEEDED",
                        "The worksheet contains too many data rows.",
                        "Upload a file with fewer rows, then retry.",
                    )

        if len(rows) < 2:
            raise UploadValidationError(
                "EMPTY_DATASET",
                "The selected worksheet does not contain a header and data row.",
                "Add at least one data row below the header, then upload the file again.",
            )

        columns = _validate_columns(rows[0])
        for raw_row in rows[1:]:
            row = _trim_row(raw_row)
            if len(row) > len(columns):
                raise UploadValidationError(
                    "MALFORMED_ROWS",
                    "A worksheet row contains more values than the header.",
                    "Align every row to the header columns, then upload the file again.",
                )

        checks.extend(
            [
                UploadCheck(
                    name="worksheet",
                    status=UploadCheckStatus.PASSED,
                    detail=f"Read worksheet '{selected}'.",
                ),
                UploadCheck(
                    name="parseability",
                    status=UploadCheckStatus.PASSED,
                    detail="Worksheet values are readable.",
                ),
                UploadCheck(
                    name="values_only",
                    status=UploadCheckStatus.PASSED,
                    detail="Workbook values were read without formula expressions.",
                ),
            ]
        )
        return ExcelInspection(
            worksheet=selected,
            available_worksheets=available,
            row_count=len(rows) - 1,
            column_count=len(columns),
            columns=columns,
            checks=tuple(checks),
        )
    except UploadValidationError:
        raise
    except (
        BadZipFile,
        InvalidFileException,
        KeyError,
        LargeZipFile,
        OSError,
        ParseError,
        RuntimeError,
        ValueError,
        zlib.error,
    ) as exc:
        raise UploadValidationError(
            "UNPARSEABLE_XLSX",
            "The workbook could not be parsed safely.",
            "Open the file in a spreadsheet app, save it as .xlsx, and retry.",
        ) from exc
    finally:
        if workbook is not None:
            workbook.close()
