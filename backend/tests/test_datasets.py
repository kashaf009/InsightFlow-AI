from collections.abc import Iterator
from io import BytesIO
from time import time
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.core.errors import StorageWriteError
from app.db.base import Base
from app.db.models import Dataset, DatasetVersion, Project, Run
from app.db.session import get_db_session
from app.main import create_app
from app.services.storage import get_storage
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "dataset-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")


class MemoryStorage:
    """Deterministic private-storage test double."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = content

    def delete(self, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop(key, None)


class FailingStorage(MemoryStorage):
    def put(self, key: str, content: bytes, content_type: str) -> None:
        del key, content, content_type
        raise StorageWriteError()


class FailingCommitSession(Session):
    def commit(self) -> None:
        raise SQLAlchemyError("test database failure")


@pytest.fixture
def dataset_client() -> Iterator[tuple[TestClient, Session, MemoryStorage, object]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    storage = MemoryStorage()
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        supabase_jwt_secret=TEST_SECRET,
        supabase_jwt_audience="authenticated",
        max_upload_mb=1,
    )

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    application.dependency_overrides[get_storage] = lambda: storage
    session.add(
        Project(
            id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
            owner_id=USER_A,
            name="Sales",
        )
    )
    session.commit()
    with TestClient(application) as client:
        yield client, session, storage, engine
    session.close()
    engine.dispose()


def auth_header(user_id: UUID) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


PROJECT_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


def csv_file() -> tuple[str, bytes, str]:
    return "sales.csv", b"date,revenue\n2026-01-01,12.50\n", "text/csv"


def xlsx_file(*, multiple_sheets: bool = False) -> tuple[str, bytes, str]:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["date", "revenue"])
    sheet.append(["2026-01-01", 12.50])
    if multiple_sheets:
        workbook.create_sheet("Notes").append(["not", "the", "data"])
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return (
        "sales.xlsx",
        output.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def corrupt_zip_member(source: bytes, member_name: str) -> bytes:
    corrupted = bytearray(source)
    with ZipFile(BytesIO(source)) as archive:
        info = archive.getinfo(member_name)
        assert info.compress_type == ZIP_DEFLATED
        data_offset = info.header_offset + 30 + len(info.filename.encode("utf-8")) + len(info.extra)
        corruption_offset = data_offset + max(info.compress_size // 2, 1)
    corrupted[corruption_offset] ^= 0xFF
    return bytes(corrupted)


def assert_error_response(response, status_code: int, code: str) -> dict:
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"error"}
    assert {"code", "message", "next_step", "request_id"} <= set(body["error"])
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert body["error"]["next_step"]
    assert body["error"]["request_id"] == response.headers["x-request-id"]
    return body["error"]


def assert_no_upload_side_effects(session: Session, storage: MemoryStorage) -> None:
    assert storage.objects == {}
    assert session.query(Dataset).count() == 0
    assert session.query(DatasetVersion).count() == 0
    assert session.query(Run).count() == 0


def test_owner_uploads_and_reads_back_immutable_raw_metadata(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, storage, _engine = dataset_client
    filename, content, content_type = csv_file()

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        files={"file": (filename, content, content_type)},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["source_filename"] == filename
    assert payload["row_count"] == 1
    assert payload["column_count"] == 2
    assert payload["raw_version"]["version"] == 1
    assert payload["raw_version"]["kind"] == "raw"
    assert payload["ingestion_run"]["status"] == "queued"
    assert payload["ingestion_run"]["run_type"] == "ingestion"
    assert "storage_path" not in payload
    assert len(storage.objects) == 1
    assert next(iter(storage.objects.values())) == content

    read_response = client.get(
        f"/api/v1/datasets/{payload['id']}",
        headers=auth_header(USER_A),
    )
    assert read_response.status_code == 200
    assert read_response.json()["id"] == payload["id"]


def test_other_user_cannot_upload_to_project_or_read_dataset(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, storage, _engine = dataset_client
    filename, content, content_type = csv_file()

    upload_response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_B),
        files={"file": (filename, content, content_type)},
    )
    assert upload_response.status_code == 404
    assert upload_response.json()["error"]["code"] == "PROJECT_NOT_FOUND"
    assert storage.objects == {}

    owner_response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        files={"file": (filename, content, content_type)},
    )
    dataset_id = owner_response.json()["id"]
    read_response = client.get(
        f"/api/v1/datasets/{dataset_id}",
        headers=auth_header(USER_B),
    )
    assert read_response.status_code == 404
    assert read_response.json()["error"]["code"] == "DATASET_NOT_FOUND"


@pytest.mark.parametrize(
    ("filename", "content", "content_type", "code"),
    [
        ("sales", b"date,revenue\n2026-01-01,12\n", "text/csv", "UNSUPPORTED_FILE_TYPE"),
        ("sales.xls", b"not an xls", "application/vnd.ms-excel", "UNSUPPORTED_FILE_TYPE"),
        (
            "sales.xlsm",
            b"not a macro workbook",
            "application/vnd.ms-excel.sheet.macroEnabled.12",
            "MACRO_ENABLED_WORKBOOK",
        ),
        ("sales.csv", b"date,revenue\n2026-01-01,12\n", "application/json", "MIME_TYPE_MISMATCH"),
        ("sales.csv", b"date,revenue\n2026-01-01,12,extra\n", "text/csv", "MALFORMED_ROWS"),
    ],
)
def test_invalid_uploads_use_error_envelope_and_have_no_side_effects(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
    filename: str,
    content: bytes,
    content_type: str,
    code: str,
) -> None:
    client, session, storage, _engine = dataset_client

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        files={"file": (filename, content, content_type)},
    )

    assert_error_response(response, 400, code)
    assert_no_upload_side_effects(session, storage)


def test_missing_upload_file_uses_validation_envelope_without_side_effects(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, _engine = dataset_client

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
    )

    assert_error_response(response, 422, "VALIDATION_ERROR")
    assert_no_upload_side_effects(session, storage)


def test_multi_sheet_upload_error_includes_available_worksheets_without_side_effects(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, _engine = dataset_client
    filename, content, content_type = xlsx_file(multiple_sheets=True)

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        files={"file": (filename, content, content_type)},
    )

    error = assert_error_response(response, 400, "WORKSHEET_REQUIRED")
    assert error["details"] == {"available_worksheets": ["Sales", "Notes"]}
    assert_no_upload_side_effects(session, storage)


def test_unknown_worksheet_upload_returns_error_envelope_without_side_effects(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, _engine = dataset_client
    filename, content, content_type = xlsx_file(multiple_sheets=True)

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        data={"worksheet": "Missing"},
        files={"file": (filename, content, content_type)},
    )

    error = assert_error_response(response, 400, "WORKSHEET_NOT_FOUND")
    assert error["details"] == {"available_worksheets": ["Sales", "Notes"]}
    assert_no_upload_side_effects(session, storage)


def test_corrupted_xlsx_upload_returns_error_envelope_without_side_effects(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, _engine = dataset_client
    filename, content, content_type = xlsx_file()
    corrupted = corrupt_zip_member(content, "xl/worksheets/sheet1.xml")

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        files={"file": (filename, corrupted, content_type)},
    )

    assert_error_response(response, 400, "UNPARSEABLE_XLSX")
    assert_no_upload_side_effects(session, storage)


def test_owner_uploads_xlsx_with_selected_worksheet_and_preserves_source(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, _engine = dataset_client
    filename, content, content_type = xlsx_file(multiple_sheets=True)

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        data={"worksheet": "Sales"},
        files={"file": (filename, content, content_type)},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["schema_json"]["worksheet"] == "Sales"
    assert payload["schema_json"]["available_worksheets"] == ["Sales", "Notes"]
    assert payload["row_count"] == 1
    assert next(iter(storage.objects.values())) == content
    assert session.query(Dataset).count() == 1


def test_storage_failure_returns_safe_error_without_metadata(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, _storage, _engine = dataset_client
    failing = FailingStorage()
    client.app.dependency_overrides[get_storage] = lambda: failing
    filename, content, content_type = csv_file()

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        files={"file": (filename, content, content_type)},
    )

    assert_error_response(response, 503, "STORAGE_WRITE_FAILED")
    assert session.query(Project).count() == 1


def test_database_failure_cleans_up_stored_object(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, engine = dataset_client
    session.close()
    failing_session = FailingCommitSession(bind=engine)

    def override_failing_session() -> Iterator[Session]:
        yield failing_session

    client.app.dependency_overrides[get_db_session] = override_failing_session
    filename, content, content_type = csv_file()

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
        headers=auth_header(USER_A),
        files={"file": (filename, content, content_type)},
    )

    assert_error_response(response, 503, "DATASET_PERSISTENCE_FAILED")
    assert storage.objects == {}
    assert len(storage.deleted) == 1
    failing_session.close()


def test_owner_lists_project_datasets_newest_first_and_bounded(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, _storage, _engine = dataset_client
    filename, content, content_type = csv_file()
    for _ in range(2):
        uploaded = client.post(
            f"/api/v1/projects/{PROJECT_ID}/datasets/upload",
            headers=auth_header(USER_A),
            files={"file": (filename, content, content_type)},
        )
        assert uploaded.status_code == 201

    response = client.get(
        f"/api/v1/projects/{PROJECT_ID}/datasets?limit=1&offset=0",
        headers=auth_header(USER_A),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["limit"] == 1
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["project_id"] == PROJECT_ID
    assert item["source_filename"] == filename
    assert item["raw_version"]["version"] == 1
    assert "storage_path" not in item
    assert "ingestion_run" not in item

    second_page = client.get(
        f"/api/v1/projects/{PROJECT_ID}/datasets?limit=1&offset=1",
        headers=auth_header(USER_A),
    )
    assert second_page.status_code == 200
    assert second_page.json()["items"][0]["id"] != item["id"]

    invalid = client.get(
        f"/api/v1/projects/{PROJECT_ID}/datasets?limit=0",
        headers=auth_header(USER_A),
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


def test_other_user_cannot_list_project_datasets(
    dataset_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, _storage, _engine = dataset_client

    foreign = client.get(
        f"/api/v1/projects/{PROJECT_ID}/datasets",
        headers=auth_header(USER_B),
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "PROJECT_NOT_FOUND"

    no_auth = client.get(f"/api/v1/projects/{PROJECT_ID}/datasets")
    assert no_auth.status_code == 401

    missing = client.get(
        "/api/v1/projects/bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb/datasets",
        headers=auth_header(USER_A),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "PROJECT_NOT_FOUND"
