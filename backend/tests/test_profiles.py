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
from app.db.models import (
    AnalysisResult,
    Dataset,
    DatasetVersion,
    Project,
    Run,
    RunStatus,
    RunType,
)
from app.db.repositories.runs import RunRepository
from app.db.session import get_db_session
from app.main import create_app
from app.services.run_tasks import process_profile_run
from app.services.storage import get_cleaned_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from phase3_fixtures import (
    PHASE3_EXPECTED_PREVIEW_ROWS,
    PHASE3_EXPECTED_PROFILE,
    empty_preview_parquet_bytes,
    phase3_sales_parquet_bytes,
)

TEST_SECRET = "profile-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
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
            "name": ["A-100", "A-101", "A-102", "A-103", "A-104"],
            "amount": ["12.50", "18.00", "7.25", "90.00", "4.00"],
        }
    )
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    return output.getvalue()


def profile_payload() -> dict:
    return {
        "profile_version": "1.0",
        "row_count": 5,
        "column_count": 2,
        "missing_value_count": 0,
        "missing_value_percent": 0.0,
        "duplicate_row_count": 0,
        "columns": [
            {
                "name": "name",
                "position": 1,
                "inferred_type": "string",
                "non_null_count": 5,
                "missing_count": 0,
                "missing_percent": 0.0,
                "distinct_count": 5,
                "categorical_summary": {
                    "distinct_count": 5,
                    "top_values": [
                        {"value": "A-100", "count": 1},
                        {"value": "A-101", "count": 1},
                        {"value": "A-102", "count": 1},
                        {"value": "A-103", "count": 1},
                        {"value": "A-104", "count": 1},
                    ],
                },
                "anomalies": [],
            },
            {
                "name": "amount",
                "position": 2,
                "inferred_type": "number",
                "non_null_count": 5,
                "missing_count": 0,
                "missing_percent": 0.0,
                "distinct_count": 5,
                "numeric_summary": {
                    "minimum": 4.0,
                    "maximum": 90.0,
                    "mean": 26.35,
                    "median": 12.5,
                    "p25": 7.25,
                    "p75": 18.0,
                },
                "anomalies": [],
            },
        ],
        "anomalies": [],
    }


@pytest.fixture
def profile_client() -> Iterator[tuple[TestClient, Session, MemoryStorage, object]]:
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

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    application.dependency_overrides[get_cleaned_storage] = lambda: storage

    session.add_all(
        [
            Project(id=PROJECT_ID, owner_id=USER_A, name="Sales"),
            Dataset(
                id=DATASET_ID,
                project_id=PROJECT_ID,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="projects/sales/raw/v1/sales.csv",
                row_count=5,
                column_count=2,
                schema_json={"format": "csv"},
            ),
            DatasetVersion(
                id=VERSION_ID,
                dataset_id=DATASET_ID,
                version=1,
                kind="raw",
                storage_path="projects/sales/raw/v1/sales.csv",
                parquet_storage_path="projects/sales/derived/v1/data.parquet",
                row_count=5,
            ),
        ]
    )
    storage.objects["projects/sales/derived/v1/data.parquet"] = parquet_bytes()
    session.commit()
    with TestClient(application) as client:
        yield client, session, storage, engine
    session.close()
    engine.dispose()


def test_profile_endpoint_returns_persisted_profile(
    profile_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, _storage, _engine = profile_client
    run = Run(
        project_id=PROJECT_ID,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
        run_type=RunType.PROFILING.value,
        status=RunStatus.SUCCEEDED.value,
        summary_json={"row_count": 5, "column_count": 2, "format": "profile"},
    )
    session.add(run)
    session.flush()
    session.add(
        AnalysisResult(
            dataset_id=DATASET_ID,
            run_id=run.id,
            result_type="profile",
            payload_json=profile_payload(),
        )
    )
    session.commit()

    response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/profile",
        headers=auth_header(USER_A),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "succeeded"
    assert payload["profile"]["row_count"] == 5
    assert payload["profile"]["columns"][1]["numeric_summary"]["p25"] == 7.25
    assert "storage_path" not in response.text


def test_preview_endpoint_returns_stable_pages(
    profile_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, _storage, _engine = profile_client

    response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/preview?page=2&page_size=2",
        headers=auth_header(USER_A),
    )

    assert response.status_code == 200
    assert response.json() == {
        "dataset_id": str(DATASET_ID),
        "version": 1,
        "page": 2,
        "page_size": 2,
        "total_rows": 5,
        "total_pages": 3,
        "columns": [
            {"name": "name", "inferred_type": "string"},
            {"name": "amount", "inferred_type": "string"},
        ],
        "rows": [
            {"name": "A-102", "amount": "7.25"},
            {"name": "A-103", "amount": "90.00"},
        ],
    }


def test_profile_and_preview_are_owner_scoped(
    profile_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, _session, _storage, _engine = profile_client

    profile_response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/profile",
        headers=auth_header(USER_B),
    )
    preview_response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/preview",
        headers=auth_header(USER_B),
    )

    assert profile_response.status_code == 404
    assert profile_response.json()["error"]["code"] == "DATASET_NOT_FOUND"
    assert preview_response.status_code == 404
    assert preview_response.json()["error"]["code"] == "DATASET_NOT_FOUND"


def test_profile_and_preview_report_not_ready_artifacts(
    profile_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, _storage, _engine = profile_client
    version = session.get(DatasetVersion, VERSION_ID)
    assert version is not None
    version.parquet_storage_path = None
    session.commit()

    profile_response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/profile",
        headers=auth_header(USER_A),
    )
    preview_response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/preview",
        headers=auth_header(USER_A),
    )

    assert profile_response.status_code == 200
    assert profile_response.json()["status"] == "not_ready"
    assert preview_response.status_code == 409
    assert preview_response.json()["error"]["code"] == "DATASET_NOT_READY"


def test_profile_worker_persists_fixture_and_api_reads_back_profile_and_preview(
    profile_client: tuple[TestClient, Session, MemoryStorage, object], monkeypatch
) -> None:
    client, session, storage, engine = profile_client
    version = session.get(DatasetVersion, VERSION_ID)
    dataset = session.get(Dataset, DATASET_ID)
    assert version is not None
    assert dataset is not None
    artifact_key = version.parquet_storage_path
    assert artifact_key is not None
    artifact = phase3_sales_parquet_bytes()
    storage.objects[artifact_key] = artifact
    version.row_count = 6
    dataset.row_count = 6
    dataset.column_count = 4
    session.commit()

    run = Run(
        project_id=PROJECT_ID,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
        run_type=RunType.PROFILING.value,
        status=RunStatus.QUEUED.value,
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    monkeypatch.setattr("app.services.run_tasks.get_engine", lambda _url: engine)

    process_profile_run(
        run.id,
        USER_A,
        Settings(_env_file=None, database_url="sqlite+pysqlite://"),
        storage,
    )

    session.expire_all()
    refreshed_run = session.get(Run, run.id)
    result = session.query(AnalysisResult).filter(AnalysisResult.run_id == run.id).one()
    assert refreshed_run is not None
    assert refreshed_run.status == RunStatus.SUCCEEDED.value
    assert result.payload_json == PHASE3_EXPECTED_PROFILE
    assert storage.objects[artifact_key] == artifact

    profile_response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/profile",
        headers=auth_header(USER_A),
    )
    assert profile_response.status_code == 200
    assert profile_response.json()["profile"] == PHASE3_EXPECTED_PROFILE

    preview_text = ""
    for page, expected_rows in enumerate(
        (
            PHASE3_EXPECTED_PREVIEW_ROWS[0:2],
            PHASE3_EXPECTED_PREVIEW_ROWS[2:4],
            PHASE3_EXPECTED_PREVIEW_ROWS[4:6],
        ),
        start=1,
    ):
        preview_response = client.get(
            f"/api/v1/datasets/{DATASET_ID}/preview?page={page}&page_size=2",
            headers=auth_header(USER_A),
        )
        assert preview_response.status_code == 200
        assert preview_response.json()["rows"] == expected_rows
        assert preview_response.json()["total_rows"] == 6
        assert preview_response.json()["total_pages"] == 3
        preview_text = preview_response.text

    assert "storage_path" not in profile_response.text
    assert "storage_path" not in preview_text


@pytest.mark.parametrize("query", ["page=0", "page_size=0", "page_size=101"])
def test_preview_rejects_invalid_pagination(
    profile_client: tuple[TestClient, Session, MemoryStorage, object], query: str
) -> None:
    client, _session, _storage, _engine = profile_client

    response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/preview?{query}",
        headers=auth_header(USER_A),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]


def test_preview_returns_empty_page_for_empty_artifact(
    profile_client: tuple[TestClient, Session, MemoryStorage, object],
) -> None:
    client, session, storage, _engine = profile_client
    version = session.get(DatasetVersion, VERSION_ID)
    assert version is not None
    assert version.parquet_storage_path is not None
    storage.objects[version.parquet_storage_path] = empty_preview_parquet_bytes()

    response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/preview?page=1&page_size=10",
        headers=auth_header(USER_A),
    )

    assert response.status_code == 200
    assert response.json() == {
        "dataset_id": str(DATASET_ID),
        "version": 1,
        "page": 1,
        "page_size": 10,
        "total_rows": 0,
        "total_pages": 0,
        "columns": [
            {"name": "order_id", "inferred_type": "string"},
            {"name": "amount", "inferred_type": "string"},
            {"name": "segment", "inferred_type": "string"},
            {"name": "closed_at", "inferred_type": "string"},
        ],
        "rows": [],
    }


def test_failed_profile_retains_artifact_and_retry_can_succeed(
    profile_client: tuple[TestClient, Session, MemoryStorage, object], monkeypatch
) -> None:
    client, session, storage, engine = profile_client
    version = session.get(DatasetVersion, VERSION_ID)
    assert version is not None
    assert version.parquet_storage_path is not None
    artifact = phase3_sales_parquet_bytes()
    storage.objects[version.parquet_storage_path] = artifact
    failed_run = RunRepository.create_queued(
        session,
        PROJECT_ID,
        USER_A,
        run_type=RunType.PROFILING,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
    )
    assert failed_run is not None
    monkeypatch.setattr("app.services.run_tasks.get_engine", lambda _url: engine)

    def fail_profile(_content: bytes):
        raise RuntimeError("profile fixture failure")

    with monkeypatch.context() as context:
        context.setattr("app.services.run_tasks.profile_parquet", fail_profile)
        process_profile_run(
            failed_run.id,
            USER_A,
            Settings(_env_file=None, database_url="sqlite+pysqlite://"),
            storage,
        )

    session.expire_all()
    failed = session.get(Run, failed_run.id)
    assert failed is not None
    assert failed.status == RunStatus.FAILED.value
    assert failed.error_code == "PROFILE_FAILED"
    assert failed.finished_at is not None
    assert session.query(AnalysisResult).filter(AnalysisResult.run_id == failed_run.id).count() == 0
    assert storage.objects[version.parquet_storage_path] == artifact

    with monkeypatch.context() as context:
        context.setattr("app.api.endpoints.profiles.process_profile_run", lambda *args: None)
        retry_response = client.post(
            f"/api/v1/datasets/{DATASET_ID}/profile/retry",
            headers=auth_header(USER_A),
        )

    assert retry_response.status_code == 200
    retry_run_id = retry_response.json()["run"]["id"]
    assert retry_run_id != str(failed_run.id)
    assert retry_response.json()["status"] == RunStatus.QUEUED.value

    process_profile_run(
        UUID(retry_run_id),
        USER_A,
        Settings(_env_file=None, database_url="sqlite+pysqlite://"),
        storage,
    )
    session.expire_all()
    retry_run = session.get(Run, UUID(retry_run_id))
    assert retry_run is not None
    assert retry_run.status == RunStatus.SUCCEEDED.value
    retry_result = (
        session.query(AnalysisResult).filter(AnalysisResult.run_id == UUID(retry_run_id)).one()
    )
    assert retry_result.payload_json == PHASE3_EXPECTED_PROFILE
