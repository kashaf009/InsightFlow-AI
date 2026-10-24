from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pyarrow.parquet as pq
import pytest
from app.config.settings import Settings
from app.core.errors import StorageWriteError, UploadValidationError
from app.services.file_validation import UploadCandidate
from app.services.parquet import materialize_to_parquet
from app.services.storage import LocalStorageAdapter, SupabaseStorageAdapter
from openpyxl import Workbook


def xlsx_bytes_with_cached_formula() -> bytes:
    workbook = Workbook()
    sales = workbook.active
    sales.title = "Sales"
    sales.append(["name", "count", "amount", "active", "day", "total"])
    sales.append(["A-100", 2, 12.5, True, date(2026, 1, 1), 12.5])
    sales.append(["A-101", 3, 8.25, False, date(2026, 1, 2), "=SUM(C2:C2)"])
    workbook.create_sheet("Notes").append(["ignored"])

    output = BytesIO()
    workbook.save(output)
    workbook.close()

    updated = BytesIO()
    with (
        ZipFile(BytesIO(output.getvalue())) as original,
        ZipFile(updated, "w", ZIP_DEFLATED) as archive,
    ):
        for item in original.infolist():
            content = original.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                content = content.replace(b"<v />", b"<v>20.75</v>", 1).replace(
                    b"<v></v>", b"<v>20.75</v>", 1
                )
            archive.writestr(item, content)
    return updated.getvalue()


def read_table(content: bytes):
    return pq.read_table(BytesIO(content))


def test_csv_materialization_is_deterministic_and_keeps_text_values() -> None:
    source = b'name,amount,notes\nA-100,001,"unchanged"\nA-101,12.50,\n'
    candidate = UploadCandidate("sales.csv", "text/csv", source)

    first = materialize_to_parquet(candidate)
    second = materialize_to_parquet(candidate)
    table = read_table(first)

    assert first == second
    assert candidate.content == source
    assert table.column_names == ["name", "amount", "notes"]
    assert table.num_rows == 2
    assert table.to_pylist() == [
        {"name": "A-100", "amount": "001", "notes": "unchanged"},
        {"name": "A-101", "amount": "12.50", "notes": ""},
    ]


def test_xlsx_materialization_uses_selected_sheet_and_cached_values() -> None:
    source = xlsx_bytes_with_cached_formula()
    candidate = UploadCandidate(
        "sales.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        source,
        worksheet="Sales",
    )

    table = read_table(materialize_to_parquet(candidate))

    assert table.column_names == ["name", "count", "amount", "active", "day", "total"]
    assert table.num_rows == 2
    assert table.to_pylist() == [
        {
            "name": "A-100",
            "count": 2,
            "amount": 12.5,
            "active": True,
            "day": datetime(2026, 1, 1),
            "total": 12.5,
        },
        {
            "name": "A-101",
            "count": 3,
            "amount": 8.25,
            "active": False,
            "day": datetime(2026, 1, 2),
            "total": 20.75,
        },
    ]


def test_xlsx_materialization_handles_mixed_cell_types_without_dropping_rows() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["id", "amount", "event_date", "active", "status"])
    sheet.append(["A-100", 12.5, date(2026, 1, 1), True, "#N/A"])
    sheet.append(["A-101", "unknown", "2026-01-02", 1, 7])
    output = BytesIO()
    workbook.save(output)
    workbook.close()

    candidate = UploadCandidate(
        "sales.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        output.getvalue(),
        worksheet="Sales",
    )

    table = read_table(materialize_to_parquet(candidate))

    assert table.column_names == ["id", "amount", "event_date", "active", "status"]
    assert table.num_rows == 2
    assert table.to_pylist() == [
        {
            "id": "A-100",
            "amount": "12.5",
            "event_date": "2026-01-01 00:00:00",
            "active": "TRUE",
            "status": "#N/A",
        },
        {
            "id": "A-101",
            "amount": "unknown",
            "event_date": "2026-01-02",
            "active": "1",
            "status": "7",
        },
    ]


def test_materialization_keeps_existing_validation_limits() -> None:
    settings = Settings(_env_file=None, max_rows=1)
    candidate = UploadCandidate("sales.csv", "text/csv", b"name\nA-100\nA-101\n")

    with pytest.raises(UploadValidationError) as raised:
        materialize_to_parquet(candidate, settings)

    assert getattr(raised.value, "code", None) == "ROW_LIMIT_EXCEEDED"


def test_local_storage_reads_private_objects_and_rejects_unsafe_keys(tmp_path) -> None:
    storage = LocalStorageAdapter(str(tmp_path))
    source = b"immutable raw bytes"
    storage.put("projects/p1/raw/v1/sales.csv", source, "text/csv")

    assert storage.get("projects/p1/raw/v1/sales.csv") == source

    for key in (
        "",
        ".",
        "..",
        "../outside",
        "/outside",
        "nested//file",
        "nested\\file",
        "nested\nfile",
    ):
        with pytest.raises(StorageWriteError) as raised:
            storage.get(key)
        assert str(raised.value) == "The original file could not be stored safely."

    assert storage.get("projects/p1/raw/v1/sales.csv") == source


def test_supabase_storage_reads_with_private_get_request(monkeypatch) -> None:
    requests = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            del exc_type, exc_value, traceback

        def read(self) -> bytes:
            return b"private object bytes"

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return Response()

    monkeypatch.setattr("app.services.storage.urlopen", fake_urlopen)
    storage = SupabaseStorageAdapter(
        Settings(
            _env_file=None,
            supabase_url="https://example.supabase.co",
            supabase_service_role_key="server-only-test-key",
        )
    )

    assert storage.get("projects/p1/derived/v1/data.parquet") == b"private object bytes"
    request, timeout = requests[0]
    assert request.method == "GET"
    assert request.full_url.endswith(
        "/storage/v1/object/raw-uploads/projects/p1/derived/v1/data.parquet"
    )
    assert request.get_header("Authorization") == "Bearer server-only-test-key"
    assert timeout == 30
