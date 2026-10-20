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
    content: bytes | None = None,
    *,
    worksheet: str | None = None,
    content_type: str | None = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ),
) -> UploadCandidate:
    return UploadCandidate(
        "quarterly sales.xlsx",
        content_type,
        xlsx_bytes() if content is None else content,
        worksheet,
    )


def rewrite_xlsx(source: bytes, replacements: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(source)) as original, ZipFile(output, "w", ZIP_DEFLATED) as updated:
        for item in original.infolist():
            updated.writestr(item, replacements.get(item.filename, original.read(item.filename)))
    return output.getvalue()


def corrupt_zip_member(source: bytes, member_name: str) -> bytes:
    corrupted = bytearray(source)
    with ZipFile(BytesIO(source)) as archive:
        info = archive.getinfo(member_name)
        assert info.compress_type == ZIP_DEFLATED
        data_offset = info.header_offset + 30 + len(info.filename.encode("utf-8")) + len(info.extra)
        corruption_offset = data_offset + max(info.compress_size // 2, 1)
    corrupted[corruption_offset] ^= 0xFF
    return bytes(corrupted)


def zip_bytes(entries: dict[str, bytes]) -> bytes:
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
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


@pytest.mark.parametrize(
    ("content", "delimiter"),
    [
        (b"order_id\tamount\nA-100\t12\n", "\t"),
        (b"order_id|amount\nA-100|12\n", "|"),
    ],
)
def test_tab_and_pipe_delimiters_are_detected_without_ambiguity(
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


@pytest.mark.parametrize(
    ("candidate", "code"),
    [
        (csv_candidate(content_type=None), "MIME_TYPE_MISMATCH"),
        (csv_candidate(content_type="application/json"), "MIME_TYPE_MISMATCH"),
        (xlsx_candidate(content_type=None), "MIME_TYPE_MISMATCH"),
        (xlsx_candidate(content_type="application/json"), "MIME_TYPE_MISMATCH"),
    ],
)
def test_missing_and_mismatched_mime_types_are_rejected(
    candidate: UploadCandidate, code: str
) -> None:
    assert_upload_error(candidate, code)


def test_xlsx_mime_parameters_are_normalized_before_validation() -> None:
    result = validate_upload(
        xlsx_candidate(
            content_type=(
                "Application/VND.OPENXMLFORMATS-OFFICEDOCUMENT.SPREADSHEETML.SHEET; charset=binary"
            )
        )
    )

    assert (
        result.content_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@pytest.mark.parametrize(
    ("filename", "code"),
    [
        ("", "UNSUPPORTED_FILE_TYPE"),
        ("sales", "UNSUPPORTED_FILE_TYPE"),
        ("sales.", "UNSUPPORTED_FILE_TYPE"),
        ("sales.xls", "UNSUPPORTED_FILE_TYPE"),
        ("sales.xlsb", "UNSUPPORTED_FILE_TYPE"),
        ("sales.xltx", "UNSUPPORTED_FILE_TYPE"),
        ("sales.xlsm", "MACRO_ENABLED_WORKBOOK"),
        ("template.XLTM", "MACRO_ENABLED_WORKBOOK"),
        ("addin.xlam", "MACRO_ENABLED_WORKBOOK"),
    ],
)
def test_extension_matrix_rejects_missing_unsupported_and_macro_files(
    filename: str, code: str
) -> None:
    assert_upload_error(
        UploadCandidate(filename, "text/csv", b"date,revenue\n2026-01-01,12\n"), code
    )


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        (r"C:\\exports\\Q4 sales.csv", "Q4 sales.csv"),
        ("../../Q4\tsales?.CSV", "Q4 sales.csv"),
        (".hidden.csv", "hidden.csv"),
    ],
)
def test_filename_sanitization_removes_path_control_and_unsafe_boundaries(
    filename: str, expected: str
) -> None:
    result = validate_upload(csv_candidate(filename=filename))

    assert result.filename == expected


def test_filename_sanitization_is_bounded_at_the_storage_column_limit() -> None:
    result = validate_upload(csv_candidate(filename=f"{'a' * 200}.CSV"))

    assert len(result.filename) == 120
    assert result.filename.endswith(".csv")


def test_empty_files_are_rejected() -> None:
    assert_upload_error(csv_candidate(b""), "EMPTY_FILE")
    assert_upload_error(xlsx_candidate(b""), "EMPTY_FILE")
    assert_upload_error(csv_candidate(b" \n\t\n"), "EMPTY_FILE")
    assert_upload_error(csv_candidate(b"date,revenue\n"), "EMPTY_DATASET")


@pytest.mark.parametrize(
    "content",
    [
        b"date,revenue\n2026-01-01,12\n",
        b"date,revenue\n2026-01-01,12\n\n",
    ],
)
def test_csv_row_limit_accepts_the_configured_number_of_data_rows(content: bytes) -> None:
    result = validate_upload(csv_candidate(content), Settings(_env_file=None, max_rows=1))

    assert result.row_count == 1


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


@pytest.mark.parametrize(
    "content",
    [
        b",revenue\n2026-01-01,12\n",
        b"date,\n2026-01-01,12\n",
        b"date,  \n2026-01-01,12\n",
    ],
)
def test_csv_blank_headers_are_rejected_as_invalid_header(content: bytes) -> None:
    assert_upload_error(csv_candidate(content), "INVALID_HEADER")


def test_csv_rows_with_missing_columns_return_malformed_rows() -> None:
    assert_upload_error(
        csv_candidate(b"date,revenue,region\n2026-01-01,12\n"),
        "MALFORMED_ROWS",
    )


def test_csv_duplicate_headers_are_rejected_case_insensitively_after_trimming() -> None:
    assert_upload_error(
        csv_candidate(b"Date, date \n2026-01-01,12\n"),
        "DUPLICATE_COLUMNS",
    )


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"date,revenue\n", "EMPTY_DATASET"),
        (b"date,revenue\n\n", "EMPTY_DATASET"),
        (b'date,revenue\n"2026-01-01,12\n', "MALFORMED_CSV"),
        (b"date,revenue;region\n2026-01-01,12;North\n", "AMBIGUOUS_DELIMITER"),
    ],
)
def test_csv_invalid_content_matrix_has_stable_errors(content: bytes, code: str) -> None:
    assert_upload_error(csv_candidate(content), code)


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

    prefix = b"order_id\n"
    row = b"A1234\n"
    remaining = 1024 * 1024 - len(prefix)
    exact_limit = prefix + row * (remaining // len(row) - 1) + b"A1234X\n"
    result = validate_upload(csv_candidate(exact_limit), Settings(_env_file=None, max_upload_mb=1))
    assert result.size_bytes == 1024 * 1024


def test_xlsx_macro_payload_is_rejected_before_workbook_processing() -> None:
    source = xlsx_bytes()
    output = BytesIO()
    with ZipFile(BytesIO(source)) as original, ZipFile(output, "w", ZIP_DEFLATED) as updated:
        for item in original.infolist():
            updated.writestr(item, original.read(item.filename))
        updated.writestr("xl/vbaProject.bin", b"macro payload")

    assert_upload_error(xlsx_candidate(output.getvalue()), "MACRO_ENABLED_WORKBOOK")


def test_xlsx_macro_content_type_is_rejected_before_workbook_processing() -> None:
    source = xlsx_bytes()
    with ZipFile(BytesIO(source)) as archive:
        content_types = archive.read("[Content_Types].xml").replace(
            b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
            b"application/vnd.ms-excel.sheet.macroEnabled.main+xml",
        )

    content = rewrite_xlsx(source, {"[Content_Types].xml": content_types})

    assert_upload_error(xlsx_candidate(content), "MACRO_ENABLED_WORKBOOK")


def test_zip_without_xlsx_parts_is_rejected_as_invalid_structure() -> None:
    content = zip_bytes({"not-a-workbook.txt": b"not an xlsx"})

    assert_upload_error(xlsx_candidate(content), "INVALID_XLSX_STRUCTURE")


def test_xlsx_header_only_and_duplicate_headers_are_rejected() -> None:
    header_only = Workbook()
    header_only.active.append(["date", "revenue"])
    header_output = BytesIO()
    header_only.save(header_output)
    header_only.close()
    assert_upload_error(xlsx_candidate(header_output.getvalue()), "EMPTY_DATASET")

    duplicate = Workbook()
    duplicate_sheet = duplicate.active
    duplicate_sheet.append(["Date", " date "])
    duplicate_sheet.append(["2026-01-01", 12])
    duplicate_output = BytesIO()
    duplicate.save(duplicate_output)
    duplicate.close()
    assert_upload_error(xlsx_candidate(duplicate_output.getvalue()), "DUPLICATE_COLUMNS")


def test_xlsx_row_limit_is_checked_before_reading_all_rows() -> None:
    assert_upload_error(
        xlsx_candidate(xlsx_bytes()),
        "ROW_LIMIT_EXCEEDED",
        Settings(_env_file=None, max_rows=1),
    )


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


def test_corrupted_xlsx_zip_member_returns_stable_unparseable_error() -> None:
    content = corrupt_zip_member(xlsx_bytes(), "xl/worksheets/sheet1.xml")

    assert_upload_error(xlsx_candidate(content), "UNPARSEABLE_XLSX")


def test_xlsx_entity_xml_is_rejected_as_unparseable() -> None:
    source = xlsx_bytes()
    with ZipFile(BytesIO(source)) as archive:
        workbook_xml = archive.read("xl/workbook.xml")
    root_start = workbook_xml.index(b"<workbook")
    workbook_xml = (
        workbook_xml[:root_start]
        + b'<!DOCTYPE workbook [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        + workbook_xml[root_start:]
    ).replace(b'name="Sales"', b'name="&xxe;"')
    content = rewrite_xlsx(source, {"xl/workbook.xml": workbook_xml})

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
