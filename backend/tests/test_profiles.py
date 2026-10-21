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
from app.db.session import get_db_session
from app.main import create_app
from app.services.storage import get_cleaned_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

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
