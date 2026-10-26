from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO
from time import time
from uuid import UUID

import jwt
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import CleaningOperation, Dataset, DatasetVersion, Project
from app.db.session import get_db_session
from app.main import create_app
from app.services.storage import get_cleaned_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "cleaning-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
SOURCE_KEY = "projects/sales/datasets/data/derived/v1/data.parquet"


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop(key, None)


def auth_header(user_id: UUID) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def parquet_bytes() -> bytes:
    table = pa.table(
        {
            "name": ["  Ada ", "Grace"],
            "amount": ["1,000", "2,000"],
        }
    )
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    return output.getvalue()


@pytest.fixture
def cleaning_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, MemoryStorage, object]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    storage = MemoryStorage()
    settings = Settings(
        _env_file=None,
        database_url="sqlite+pysqlite://",
        supabase_jwt_secret=TEST_SECRET,
        supabase_jwt_audience="authenticated",
    )
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_cleaned_storage] = lambda: storage

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    monkeypatch.setattr("app.services.run_tasks.get_engine", lambda _url: engine)

    session.add_all(
        [
            Project(id=PROJECT_ID, owner_id=USER_A, name="Sales"),
            Dataset(
                id=DATASET_ID,
                project_id=PROJECT_ID,
                name="Sales data",
                source_filename="sales.parquet",
                original_storage_path="projects/sales/raw/v1/sales.csv",
                row_count=2,
                column_count=2,
                schema_json={"format": "parquet"},
            ),
            DatasetVersion(
                id=VERSION_ID,
                dataset_id=DATASET_ID,
                version=1,
                kind="raw",
                storage_path="projects/sales/raw/v1/sales.csv",
                parquet_storage_path=SOURCE_KEY,
                row_count=2,
            ),
        ]
    )
    storage.objects[SOURCE_KEY] = parquet_bytes()
    session.commit()
    with TestClient(application) as client:
        yield client, session, storage, engine
    session.close()
    engine.dispose()


def test_preview_is_persisted_without_writing_a_dataset(
    cleaning_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, storage, _engine = cleaning_client
    original = storage.objects[SOURCE_KEY]

    response = client.post(
        f"/api/v1/datasets/{DATASET_ID}/cleaning-previews",
        headers=auth_header(USER_A),
        json={
            "plan": {
                "operations": [{"operation": "flag_duplicates", "columns": ["name", "amount"]}]
            }
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "succeeded"
    assert payload["requires_approval"] is False
    assert payload["summary"]["row_count_after"] == 2
    assert storage.objects[SOURCE_KEY] == original
    assert len(storage.objects) == 1

    readback = client.get(
        f"/api/v1/cleaning-previews/{payload['id']}",
        headers=auth_header(USER_A),
    )
    assert readback.status_code == 200
    assert readback.json()["summary"] == payload["summary"]


def test_preview_and_apply_are_owner_scoped(
    cleaning_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, _storage, _engine = cleaning_client
    response = client.post(
        f"/api/v1/datasets/{DATASET_ID}/cleaning-previews",
        headers=auth_header(USER_A),
        json={"plan": {"operations": [{"operation": "trim_whitespace"}]}},
    )
    preview_id = response.json()["id"]

    assert (
        client.get(
            f"/api/v1/cleaning-previews/{preview_id}",
            headers=auth_header(USER_B),
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/cleaning-previews/{preview_id}/apply",
            headers=auth_header(USER_B),
            json={"approved": True},
        ).status_code
        == 404
    )


def test_high_impact_apply_requires_approval_then_creates_cleaned_version(
    cleaning_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, _engine = cleaning_client
    table = pa.table({"name": ["Ada", "Grace"], "amount": [1.0, None]})
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    storage.objects[SOURCE_KEY] = output.getvalue()

    preview = client.post(
        f"/api/v1/datasets/{DATASET_ID}/cleaning-previews",
        headers=auth_header(USER_A),
        json={
            "plan": {
                "operations": [
                    {
                        "operation": "missing_values",
                        "columns": ["amount"],
                        "policy": "quarantine",
                    }
                ]
            }
        },
    )
    assert preview.status_code == 200
    preview_id = preview.json()["id"]
    assert preview.json()["requires_approval"] is True

    blocked = client.post(
        f"/api/v1/cleaning-previews/{preview_id}/apply",
        headers=auth_header(USER_A),
        json={"approved": False},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "CLEANING_APPROVAL_REQUIRED"

    applied = client.post(
        f"/api/v1/cleaning-previews/{preview_id}/apply",
        headers=auth_header(USER_A),
        json={"approved": True},
    )
    assert applied.status_code == 200
    run_id = applied.json()["run"]["id"]
    run = client.get(f"/api/v1/runs/{run_id}", headers=auth_header(USER_A))
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded"
    assert run.json()["summary_json"]["version"] == 2

    session.expire_all()
    version = session.query(DatasetVersion).filter(DatasetVersion.version == 2).one()
    operation = (
        session.query(CleaningOperation).filter(CleaningOperation.run_id == UUID(run_id)).one()
    )
    assert version.parent_version_id == VERSION_ID
    assert version.cleaning_run_id == UUID(run_id)
    assert operation.operation_type == "missing_values"
    assert operation.approved_by == USER_A
    assert len(storage.objects) == 2
    assert storage.objects[SOURCE_KEY] == output.getvalue()


def test_apply_failure_marks_run_failed_and_cleans_partial_artifact(
    cleaning_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, storage, _engine = cleaning_client
    preview = client.post(
        f"/api/v1/datasets/{DATASET_ID}/cleaning-previews",
        headers=auth_header(USER_A),
        json={"plan": {"operations": [{"operation": "flag_duplicates"}]}},
    )
    preview_id = preview.json()["id"]
    del storage.objects[SOURCE_KEY]

    applied = client.post(
        f"/api/v1/cleaning-previews/{preview_id}/apply",
        headers=auth_header(USER_A),
        json={"approved": False},
    )
    run_id = applied.json()["run"]["id"]
    run = client.get(f"/api/v1/runs/{run_id}", headers=auth_header(USER_A))
    assert run.status_code == 200
    assert run.json()["status"] == "failed"
    assert run.json()["error_code"] == "CLEANING_FAILED"
    assert len(storage.objects) == 0
