from __future__ import annotations

from collections.abc import Iterator
from time import time
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import AnalysisResult, Dataset, DatasetVersion, Project, Run, RunStatus
from app.db.session import get_db_session
from app.main import create_app
from app.services.mapping import MappingCandidate, suggest_mapping
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "mapping-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


def auth_header(user_id: UUID) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def mapping_client() -> Iterator[tuple[TestClient, Session]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        supabase_jwt_secret=TEST_SECRET,
        supabase_jwt_audience="authenticated",
    )

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    session.add_all(
        [
            Project(id=PROJECT_ID, owner_id=USER_A, name="Sales"),
            Dataset(
                id=DATASET_ID,
                project_id=PROJECT_ID,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="projects/sales/raw/v1/sales.csv",
                row_count=2,
                column_count=4,
                schema_json={
                    "columns": [
                        {"name": "closed_at", "position": 1},
                        {"name": "amount", "position": 2},
                        {"name": "order_id", "position": 3},
                        {"name": "mystery", "position": 4},
                    ],
                    "format": "csv",
                },
            ),
            DatasetVersion(
                id=VERSION_ID,
                dataset_id=DATASET_ID,
                version=1,
                kind="raw",
                storage_path="projects/sales/raw/v1/sales.csv",
                row_count=2,
            ),
        ]
    )
    session.commit()
    with TestClient(application) as client:
        yield client, session
    session.close()
    engine.dispose()


def test_mapping_suggestions_use_aliases_and_safe_type_fallback() -> None:
    suggestions = suggest_mapping(
        [
            MappingCandidate("closed_at"),
            MappingCandidate("amount"),
            MappingCandidate("when", "date"),
        ]
    )
    by_field = {item.field: item for item in suggestions}

    assert by_field["date"].suggested_column == "closed_at"
    assert by_field["date"].confidence == "high"
    assert by_field["revenue"].suggested_column == "amount"
    assert by_field["revenue"].confidence == "high"
    assert by_field["quantity"].suggested_column is None
    assert by_field["quantity"].confidence == "none"

    fallback = suggest_mapping([MappingCandidate("when", "date")])
    fallback_date = next(item for item in fallback if item.field == "date")
    assert fallback_date.suggested_column == "when"
    assert fallback_date.confidence == "low"


def test_mapping_endpoint_returns_suggestions_and_explicit_empty_mapping(
    mapping_client: tuple[TestClient, Session],
) -> None:
    client, _session = mapping_client

    response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/column-mapping",
        headers=auth_header(USER_A),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["dataset_id"] == str(DATASET_ID)
    assert [column["name"] for column in payload["columns"]] == [
        "closed_at",
        "amount",
        "order_id",
        "mystery",
    ]
    assert all(value is None for value in payload["confirmed_mapping"].values())
    suggestions = {item["field"]: item for item in payload["suggestions"]}
    assert suggestions["date"]["suggested_column"] == "closed_at"
    assert suggestions["revenue"]["suggested_column"] == "amount"
    assert payload["confirmed_at"] is None


def test_owner_confirms_mapping_and_readback_does_not_change_dataset_version(
    mapping_client: tuple[TestClient, Session],
) -> None:
    client, session = mapping_client
    dataset = session.get(Dataset, DATASET_ID)
    version = session.get(DatasetVersion, VERSION_ID)
    assert dataset is not None
    assert version is not None
    original_schema = dict(dataset.schema_json or {})
    original_storage_path = version.storage_path

    response = client.put(
        f"/api/v1/datasets/{DATASET_ID}/column-mapping",
        headers=auth_header(USER_A),
        json={
            "mapping": {
                "date": "closed_at",
                "revenue": "amount",
                "quantity": None,
                "unit_price": None,
                "order_id": "order_id",
                "product": None,
                "category": None,
                "region": None,
            }
        },
    )

    assert response.status_code == 200
    assert response.json()["confirmed_mapping"]["revenue"] == "amount"
    assert response.json()["confirmed_at"] is not None
    session.expire_all()
    dataset = session.get(Dataset, DATASET_ID)
    version = session.get(DatasetVersion, VERSION_ID)
    assert dataset is not None
    assert version is not None
    stored_mapping = dataset.column_mapping
    assert isinstance(stored_mapping, dict)
    assert stored_mapping["schema_version"] == "1.0"
    assert stored_mapping["mapping"]["quantity"] is None
    assert dataset.schema_json == original_schema
    assert version.storage_path == original_storage_path

    readback = client.get(
        f"/api/v1/datasets/{DATASET_ID}/column-mapping",
        headers=auth_header(USER_A),
    )
    assert readback.status_code == 200
    assert readback.json()["confirmed_mapping"]["date"] == "closed_at"
    assert readback.json()["confirmed_mapping"]["order_id"] == "order_id"


@pytest.mark.parametrize(
    "mapping",
    [
        {"date": "missing", "revenue": None},
        {"date": "closed_at", "revenue": "closed_at"},
    ],
)
def test_mapping_rejects_unknown_and_duplicate_source_columns(
    mapping_client: tuple[TestClient, Session], mapping: dict[str, str | None]
) -> None:
    client, _session = mapping_client
    body = {
        "mapping": {
            "date": mapping["date"],
            "revenue": mapping["revenue"],
            "quantity": None,
            "unit_price": None,
            "order_id": None,
            "product": None,
            "category": None,
            "region": None,
        }
    }

    response = client.put(
        f"/api/v1/datasets/{DATASET_ID}/column-mapping",
        headers=auth_header(USER_A),
        json=body,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_COLUMN_MAPPING"
    assert response.json()["error"]["request_id"] == response.headers["x-request-id"]


def test_mapping_is_owner_scoped_and_does_not_leak_profile_payloads(
    mapping_client: tuple[TestClient, Session],
) -> None:
    client, session = mapping_client
    run = Run(
        project_id=PROJECT_ID,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
        run_type="profiling",
        status=RunStatus.SUCCEEDED.value,
    )
    session.add(run)
    session.flush()
    session.add(
        AnalysisResult(
            dataset_id=DATASET_ID,
            run_id=run.id,
            result_type="profile",
            payload_json={
                "columns": [{"name": "mystery", "inferred_type": "date"}],
            },
        )
    )
    session.commit()

    response = client.get(
        f"/api/v1/datasets/{DATASET_ID}/column-mapping",
        headers=auth_header(USER_B),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DATASET_NOT_FOUND"
