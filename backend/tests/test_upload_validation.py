from __future__ import annotations

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from app.config.settings import Settings
from app.core.errors import UploadValidationError
from app.services.file_validation import UploadCandidate, validate_upload
from openpyxl import Workbook, load_workbook


def csv_candidate(
    content: bytes = b"date,revenue\n2026-01-01,12.50\n",
    *,
    filename: str = "sales.csv",
    content_type: str | None = "text/csv",
) -> UploadCandidate:
    return UploadCandidate(filename, content_type, content)


def xlsx_bytes(*, multiple_sheets: bool = False) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["date", "revenue"])
    sheet.append(["2026-01-01", 12.5])
    sheet.append(["2026-01-02", "=SUM(B2:B2)"])
    if multiple_sheets:
        workbook.create_sheet("Notes").append(["not", "the", "data"])
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def xlsx_candidate(
    content: bytes | None = None, *, worksheet: str | None = None
) -> UploadCandidate:
    return UploadCandidate(
        "quarterly sales.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        content or xlsx_bytes(),
        worksheet,
    )


def rewrite_xlsx(source: bytes, replacements: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(source)) as original, ZipFile(output, "w", ZIP_DEFLATED) as updated:
        for item in original.infolist():
            updated.writestr(item, replacements.get(item.filename, original.read(item.filename)))
    return output.getvalue()


def assert_upload_error(
    candidate: UploadCandidate, code: str, settings: Settings | None = None
) -> None:
    with pytest.raises(UploadValidationError) as raised:
        validate_upload(candidate, settings)
    assert raised.value.code == code
    assert raised.value.message
    assert raised.value.next_step


def test_valid_csv_returns_safe_metadata_without_changing_source_bytes() -> None:
    content = b"date,revenue\n2026-01-01,12.50\n"
    result = validate_upload(csv_candidate(content, filename="../../Q4 sales.csv"))

    assert result.filename == "Q4 sales.csv"
    assert result.format == "csv"
    assert result.row_count == 1
    assert result.column_count == 2
    assert result.columns == ("date", "revenue")
    assert result.encoding == "utf-8"
    assert result.delimiter == ","
    assert content == b"date,revenue\n2026-01-01,12.50\n"


def test_csv_accepts_common_text_mime_parameters() -> None:
    result = validate_upload(csv_candidate(content_type="text/csv; charset=utf-8"))

    assert result.content_type == "text/csv"


@pytest.mark.parametrize(
    ("content", "delimiter"),
    [
        (b'name,notes\nA,"x; y; z"\n', ","),
        (b'name;notes\nA;"x, y, z"\n', ";"),
    ],
)
def test_delimiters_inside_quoted_values_do_not_create_ambiguity(
    content: bytes, delimiter: str
) -> None:
    result = validate_upload(csv_candidate(content))

    assert result.delimiter == delimiter


def test_single_column_csv_is_valid_without_a_delimiter() -> None:
    result = validate_upload(csv_candidate(b"order_id\nA-100\n"))

    assert result.column_count == 1
    assert result.delimiter is None


def test_valid_xlsx_requires_no_sheet_selection_when_only_one_exists() -> None:
    result = validate_upload(xlsx_candidate())

    assert result.format == "xlsx"
    assert result.worksheet == "Sales"
    assert result.available_worksheets == ("Sales",)
    assert result.row_count == 2
    assert result.column_count == 2
    assert result.columns == ("date", "revenue")
    assert any(check.name == "values_only" for check in result.checks)


def test_xlsx_formula_cells_are_read_in_values_only_mode() -> None:
    content = xlsx_bytes()
    result = validate_upload(xlsx_candidate(content))

    workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    assert workbook["Sales"]["B3"].value is None
    workbook.close()
    assert result.worksheet == "Sales"


def test_multi_sheet_xlsx_requires_and_accepts_a_worksheet_selection() -> None:
    content = xlsx_bytes(multiple_sheets=True)

    with pytest.raises(UploadValidationError) as error:
        validate_upload(xlsx_candidate(content))

    assert error.value.code == "WORKSHEET_REQUIRED"
    assert error.value.details == {"available_worksheets": ["Sales", "Notes"]}
    result = validate_upload(xlsx_candidate(content, worksheet="Sales"))

    assert result.available_worksheets == ("Sales", "Notes")
    assert result.worksheet == "Sales"


def test_xlsx_trailing_empty_header_is_rejected() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet["A1"] = "order_id"
    sheet["B1"] = ""
    sheet["A2"] = "A-100"
    sheet["B2"] = ""
    output = BytesIO()
    workbook.save(output)
    workbook.close()

    assert_upload_error(xlsx_candidate(output.getvalue()), "INVALID_HEADER")


def test_missing_worksheet_is_a_stable_error() -> None:
    assert_upload_error(
        xlsx_candidate(xlsx_bytes(multiple_sheets=True), worksheet="Missing"),
        "WORKSHEET_NOT_FOUND",
    )


def test_missing_filename_is_a_stable_error() -> None:
    assert_upload_error(
        UploadCandidate(None, "text/csv", b"date,revenue\n2026-01-01,12\n"),
        "UNSUPPORTED_FILE_TYPE",
    )


def test_empty_files_are_rejected() -> None:
    assert_upload_error(csv_candidate(b""), "EMPTY_FILE")
    assert_upload_error(csv_candidate(b"date,revenue\n"), "EMPTY_DATASET")


def test_invalid_encoding_is_rejected() -> None:
    assert_upload_error(csv_candidate(b"date,revenue\n\xff,12\n"), "INVALID_ENCODING")


def test_unsupported_and_macro_enabled_extensions_are_rejected() -> None:
    assert_upload_error(
        UploadCandidate("sales.xls", "application/vnd.ms-excel", b"not an xls"),
        "UNSUPPORTED_FILE_TYPE",
    )
    assert_upload_error(
        UploadCandidate(
            "sales.xlsm",
            "application/vnd.ms-excel.sheet.macroEnabled.12",
            b"macro workbook",
        ),
        "MACRO_ENABLED_WORKBOOK",
    )


def test_mime_and_signature_mismatches_are_rejected() -> None:
    assert_upload_error(
        csv_candidate(content_type="application/octet-stream"),
        "MIME_TYPE_MISMATCH",
    )
    assert_upload_error(
        xlsx_candidate(b"date,revenue\n2026-01-01,12\n"),
        "FILE_SIGNATURE_MISMATCH",
    )
    assert_upload_error(
        csv_candidate(b"PK\x03\x04not a csv\n"),
        "FILE_SIGNATURE_MISMATCH",
    )
    assert_upload_error(
        csv_candidate(b"date,revenue\n2026-01-01,12\x00\n"),
        "FILE_SIGNATURE_MISMATCH",
    )


def test_ambiguous_delimiters_are_rejected() -> None:
    content = b"date,revenue;region\n2026-01-01,12;North\n"

    assert_upload_error(csv_candidate(content), "AMBIGUOUS_DELIMITER")


def test_malformed_rows_and_quoted_csv_are_handled() -> None:
    assert_upload_error(
        csv_candidate(b"date,revenue\n2026-01-01,12,extra\n"),
        "MALFORMED_ROWS",
    )
    assert_upload_error(
        csv_candidate(b'date,revenue\n"2026-01-01,12\n'),
        "MALFORMED_CSV",
    )

    result = validate_upload(csv_candidate(b'date,note\n2026-01-01,"12, high"\n'))
    assert result.row_count == 1


def test_row_and_byte_limits_are_enforced() -> None:
    row_limited = Settings(_env_file=None, max_rows=1)
    assert_upload_error(
        csv_candidate(b"date,revenue\n2026-01-01,12\n2026-01-02,13\n"),
        "ROW_LIMIT_EXCEEDED",
        row_limited,
    )

    byte_limited = Settings(_env_file=None, max_upload_mb=1)
    assert_upload_error(
        csv_candidate(b"date,revenue\n" + b"x" * (1024 * 1024)),
        "FILE_TOO_LARGE",
        byte_limited,
    )


def test_xlsx_macro_payload_is_rejected_before_workbook_processing() -> None:
    source = xlsx_bytes()
    output = BytesIO()
    with ZipFile(BytesIO(source)) as original, ZipFile(output, "w", ZIP_DEFLATED) as updated:
        for item in original.infolist():
            updated.writestr(item, original.read(item.filename))
        updated.writestr("xl/vbaProject.bin", b"macro payload")

    assert_upload_error(xlsx_candidate(output.getvalue()), "MACRO_ENABLED_WORKBOOK")


def test_xlsx_uncompressed_size_limit_is_checked_before_openpyxl() -> None:
    source = xlsx_bytes()
    output = BytesIO()
    with ZipFile(BytesIO(source)) as original, ZipFile(output, "w", ZIP_DEFLATED) as updated:
        for item in original.infolist():
            updated.writestr(item, original.read(item.filename))
        updated.writestr("xl/large.xml", b"x" * (1024 * 1024 + 1))

    settings = Settings(_env_file=None, max_upload_mb=2, max_uncompressed_xlsx_mb=1)
    assert_upload_error(
        xlsx_candidate(output.getvalue()),
        "XLSX_UNCOMPRESSED_SIZE_EXCEEDED",
        settings,
    )


def test_malformed_xlsx_xml_returns_a_stable_error() -> None:
    content = rewrite_xlsx(xlsx_bytes(), {"xl/workbook.xml": b"<workbook>"})

    assert_upload_error(xlsx_candidate(content), "UNPARSEABLE_XLSX")


def test_sparse_xlsx_dimensions_are_rejected_before_iteration() -> None:
    source = xlsx_bytes()
    with ZipFile(BytesIO(source)) as archive:
        sheet_xml = archive.read("xl/worksheets/sheet1.xml")
    assert b'ref="A1:B3"' in sheet_xml
    content = rewrite_xlsx(
        source,
        {"xl/worksheets/sheet1.xml": sheet_xml.replace(b'ref="A1:B3"', b'ref="A1:XFD1048576"')},
    )

    settings = Settings(_env_file=None, max_rows=2_000_000)
    assert_upload_error(xlsx_candidate(content), "COLUMN_LIMIT_EXCEEDED", settings)
