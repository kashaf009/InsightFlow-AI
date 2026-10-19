from collections.abc import Iterator
from time import time
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.core.errors import StorageWriteError
from app.db.base import Base
from app.db.models import Project
from app.db.session import get_db_session
from app.main import create_app
from app.services.storage import get_storage
from fastapi.testclient import TestClient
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

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "STORAGE_WRITE_FAILED"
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

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATASET_PERSISTENCE_FAILED"
    assert storage.objects == {}
    assert len(storage.deleted) == 1
    failing_session.close()
