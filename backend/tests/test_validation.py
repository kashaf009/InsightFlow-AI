from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from io import BytesIO
from time import time
from uuid import UUID, uuid4

import jwt
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import Dataset, DatasetVersion, Project
from app.db.session import get_db_session
from app.main import create_app
from app.schemas.mapping import ConfirmedMapping
from app.services.mapping import mapping_to_json
from app.services.storage import get_cleaned_storage
from app.services.validation import build_validation
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "validation-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
SOURCE_KEY = "projects/sales/datasets/data/derived/v1/data.parquet"
CONFIRMED_AT = "2026-10-30T10:00:00+00:00"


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
            "order_date": pa.array([datetime(2026, 1, 1, tzinfo=UTC).date()], type=pa.date32()),
            "revenue": pa.array([120.5], type=pa.float64()),
            "order_id": ["A-1"],
        }
    )
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    return output.getvalue()


def test_ready_validation_reports_every_check() -> None:
    response = build_validation(
        dataset_id=DATASET_ID,
        version_id=VERSION_ID,
        version=1,
        version_kind="raw",
        row_count=1,
        mapping=ConfirmedMapping(date="order_date", revenue="revenue", order_id="order_id"),
        mapping_confirmed=True,
        column_types={
            "order_date": pa.date32(),
            "revenue": pa.float64(),
            "order_id": pa.string(),
        },
    )

    assert response.status == "ready"
    assert [check.key for check in response.checks] == [
        "required_mapping",
        "mapped_columns_present",
        "column_types",
        "row_availability",
        "version_artifact",
    ]
    assert all(check.status == "passed" for check in response.checks)


def test_missing_revenue_is_action_required() -> None:
    response = build_validation(
        dataset_id=DATASET_ID,
        version_id=VERSION_ID,
        version=1,
        version_kind="raw",
        row_count=1,
        mapping=ConfirmedMapping(date="order_date", quantity="quantity"),
        mapping_confirmed=True,
        column_types={"order_date": pa.date32(), "quantity": pa.int64()},
    )

    mapping_check = response.checks[0]
    assert response.status == "action_required"
    assert mapping_check.status == "action_required"
    assert "Missing required: revenue (or quantity and unit price)." in mapping_check.details


def test_unconverted_numeric_strings_fail_the_type_check() -> None:
    response = build_validation(
        dataset_id=DATASET_ID,
        version_id=VERSION_ID,
        version=1,
        version_kind="raw",
        row_count=1,
        mapping=ConfirmedMapping(date="order_date", revenue="revenue"),
        mapping_confirmed=True,
        column_types={"order_date": pa.string(), "revenue": pa.string()},
    )

    type_check = response.checks[2]
    assert response.status == "action_required"
    assert type_check.status == "action_required"
    assert type_check.details == [
        "date (order_date) is string; parse it as a date.",
        "revenue (revenue) is string; parse it as a number.",
    ]


def test_missing_mapped_column_fails_presence() -> None:
    response = build_validation(
        dataset_id=DATASET_ID,
        version_id=VERSION_ID,
        version=2,
        version_kind="cleaned",
        row_count=3,
        mapping=ConfirmedMapping(date="order_date", revenue="total_sales"),
        mapping_confirmed=True,
        column_types={"order_date": pa.date32(), "amount": pa.float64()},
    )

    presence = response.checks[1]
    assert presence.status == "action_required"
    assert presence.details == ["Mapped column not found: total_sales."]


@pytest.fixture
def validation_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, MemoryStorage]]:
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
                row_count=1,
                column_count=3,
                schema_json={"format": "parquet"},
                column_mapping=mapping_to_json(
                    ConfirmedMapping(date="order_date", revenue="revenue", order_id="order_id"),
                    CONFIRMED_AT,
                ),
            ),
            DatasetVersion(
                id=VERSION_ID,
                dataset_id=DATASET_ID,
                version=1,
                kind="raw",
                storage_path="projects/sales/raw/v1/sales.csv",
                parquet_storage_path=SOURCE_KEY,
                row_count=1,
            ),
        ]
    )
    storage.objects[SOURCE_KEY] = parquet_bytes()
    session.commit()
    with TestClient(application) as client:
        yield client, storage
    session.close()
    engine.dispose()


def test_validation_endpoint_is_owner_scoped(
    validation_client: tuple[TestClient, MemoryStorage],
) -> None:
    client, _storage = validation_client

    response = client.get(f"/api/v1/datasets/{DATASET_ID}/validation", headers=auth_header(USER_A))
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["mapping_confirmed"] is True
    assert payload["version"] == 1
    assert payload["row_count"] == 1
    assert payload["checks"][2]["status"] == "passed"

    other_user = client.get(
        f"/api/v1/datasets/{DATASET_ID}/validation", headers=auth_header(USER_B)
    )
    assert other_user.status_code == 404
    assert other_user.json()["error"]["code"] == "DATASET_NOT_FOUND"

    assert client.get(f"/api/v1/datasets/{DATASET_ID}/validation").status_code == 401


def test_validation_endpoint_hides_unreadable_artifacts(
    validation_client: tuple[TestClient, MemoryStorage],
) -> None:
    client, storage = validation_client
    storage.objects[SOURCE_KEY] = b"not a parquet file"

    response = client.get(f"/api/v1/datasets/{DATASET_ID}/validation", headers=auth_header(USER_A))

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "action_required"
    assert payload["checks"][4]["status"] == "action_required"
    assert payload["checks"][4]["summary"] == "The latest version artifact is not readable yet."


def test_unknown_dataset_returns_not_found(
    validation_client: tuple[TestClient, MemoryStorage],
) -> None:
    client, _storage = validation_client

    response = client.get(f"/api/v1/datasets/{uuid4()}/validation", headers=auth_header(USER_A))

    assert response.status_code == 404
