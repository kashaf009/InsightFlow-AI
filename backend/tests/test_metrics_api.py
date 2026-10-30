"""Owner-scoped metrics API tests with persisted results."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from io import BytesIO, StringIO
from time import time
from uuid import UUID

import jwt
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import AnalysisResult, Dataset, DatasetVersion, Project, Run
from app.db.session import get_db_session
from app.main import create_app
from app.schemas.mapping import ConfirmedMapping
from app.services.mapping import mapping_to_json
from app.services.storage import get_cleaned_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from phase5_fixtures import (
    PHASE5_EXPECTED,
    PHASE5_MAPPING,
    PHASE5_MIXED_CURRENCY_CSV,
    PHASE5_SALES_CSV,
)

TEST_SECRET = "metrics-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
VERSION_2_ID = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")
PARQUET_KEY = "projects/sales/datasets/data/derived/v1/data.parquet"
PARQUET_V2_KEY = "projects/sales/datasets/data/derived/v2/data.parquet"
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


def table_from_csv(content: bytes) -> pa.Table:
    parsed = list(csv.DictReader(StringIO(content.decode("utf-8"))))
    columns = {
        name: [row[name] if row[name].strip() else None for row in parsed] for name in parsed[0]
    }
    return pa.table(columns)


def parquet_from_csv(content: bytes) -> bytes:
    output = BytesIO()
    pq.write_table(table_from_csv(content), output, compression="snappy", use_dictionary=False)
    return output.getvalue()


@pytest.fixture
def metrics_client() -> Iterator[tuple[TestClient, Session, MemoryStorage]]:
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
                row_count=12,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            DatasetVersion(
                id=VERSION_ID,
                dataset_id=DATASET_ID,
                version=1,
                kind="raw",
                storage_path="projects/sales/raw/v1/sales.csv",
                parquet_storage_path=PARQUET_KEY,
                row_count=12,
            ),
        ]
    )
    storage.objects[PARQUET_KEY] = parquet_from_csv(PHASE5_SALES_CSV)
    session.commit()
    with TestClient(application) as client:
        yield client, session, storage
    session.close()
    engine.dispose()


def query(
    client: TestClient,
    payload: dict | None = None,
    *,
    user_id: UUID = USER_A,
    dataset_id: UUID = DATASET_ID,
):
    return client.post(
        f"/api/v1/datasets/{dataset_id}/metrics/query",
        json=payload if payload is not None else {},
        headers=auth_header(user_id),
    )


def test_metrics_query_returns_and_persists_hand_calculated_kpis(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, session, _storage = metrics_client
    response = query(client)

    assert response.status_code == 200
    payload = response.json()
    assert payload["metric_version"] == "1.0"
    assert payload["dataset_version"] == 1
    assert payload["version_kind"] == "raw"
    assert payload["row_count"] == 12
    assert payload["anchor_date"] == PHASE5_EXPECTED["anchor_date"]
    assert payload["date_range"] == {
        "kind": "full",
        "start": PHASE5_EXPECTED["first_date"],
        "end": PHASE5_EXPECTED["anchor_date"],
        "unit": None,
        "count": None,
        "offset": None,
    }
    values = {result["metric"]: result["value"] for result in payload["metrics"]}
    assert values["revenue"] == 865.5
    assert values["units_sold"] == 17.0
    assert values["order_count"] == 11.0
    assert values["average_order_value"] == 78.68
    assert payload["result_id"]
    assert payload["computed_at"]

    stored = session.scalars(
        select(AnalysisResult).where(AnalysisResult.result_type == "metrics_query")
    ).one()
    assert stored.dataset_id == DATASET_ID
    assert stored.payload_json["metric_version"] == "1.0"
    assert stored.payload_json["metrics"][0]["value"] == 865.5
    run = session.get(Run, stored.run_id)
    assert run is not None
    assert run.run_type == "analysis"
    assert run.status == "succeeded"
    assert run.dataset_version_id == VERSION_ID


def test_metrics_query_uses_latest_version_or_explicit_version(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, session, storage = metrics_client
    january_only = b"\n".join(
        [b"order_id,order_date,revenue,quantity,unit_price,product,category,region"]
        + [
            line
            for line in PHASE5_SALES_CSV.splitlines()[1:]
            if line.split(b",")[1].startswith(b"2026-01")
        ]
    )
    session.add(
        DatasetVersion(
            id=VERSION_2_ID,
            dataset_id=DATASET_ID,
            version=2,
            kind="cleaned",
            storage_path=PARQUET_V2_KEY,
            parquet_storage_path=PARQUET_V2_KEY,
            parent_version_id=VERSION_ID,
            row_count=3,
        )
    )
    storage.objects[PARQUET_V2_KEY] = parquet_from_csv(january_only)
    session.commit()

    latest = query(client, {"metrics": ["revenue"]}).json()
    assert latest["dataset_version"] == 2
    assert latest["version_kind"] == "cleaned"
    assert latest["metrics"][0]["value"] == 320.5

    explicit = query(client, {"metrics": ["revenue"], "version_id": str(VERSION_ID)}).json()
    assert explicit["dataset_version"] == 1
    assert explicit["metrics"][0]["value"] == 865.5


def test_metrics_query_is_owner_scoped(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, _session, _storage = metrics_client

    unowned = query(client, user_id=USER_B)
    assert unowned.status_code == 404
    assert unowned.json()["error"]["code"] == "DATASET_NOT_FOUND"

    unowned_version = query(client, {"version_id": str(VERSION_ID)}, user_id=USER_B)
    assert unowned_version.status_code == 404
    assert unowned_version.json()["error"]["code"] == "DATASET_VERSION_NOT_FOUND"


def test_metrics_query_reports_not_ready_and_unreadable_artifacts(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, session, storage = metrics_client
    version = session.get(DatasetVersion, VERSION_ID)
    assert version is not None
    version.parquet_storage_path = None
    session.commit()

    not_ready = query(client)
    assert not_ready.status_code == 409
    assert not_ready.json()["error"]["code"] == "DATASET_NOT_READY"

    version.parquet_storage_path = PARQUET_KEY
    session.commit()
    storage.objects[PARQUET_KEY] = b"not a parquet file"
    unreadable = query(client)
    assert unreadable.status_code == 503
    assert unreadable.json()["error"]["code"] == "METRICS_UNAVAILABLE"


def test_metrics_query_rejects_invalid_periods_and_bounds(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, _session, _storage = metrics_client

    invalid_range = query(
        client,
        {"date_range": {"kind": "absolute", "start": "2026-05-01", "end": "2026-01-01"}},
    )
    assert invalid_range.status_code == 422
    assert invalid_range.json()["error"]["code"] == "VALIDATION_ERROR"

    overlap = query(
        client,
        {
            "metrics": ["revenue"],
            "compare": {
                "period_a": {"kind": "absolute", "start": "2026-01-01", "end": "2026-03-31"},
                "period_b": {"kind": "absolute", "start": "2026-03-01", "end": "2026-04-30"},
            },
        },
    )
    assert overlap.status_code == 422
    assert overlap.json()["error"]["code"] == "INVALID_PERIODS"

    too_many_buckets = query(
        client,
        {
            "metrics": ["revenue"],
            "date_range": {"kind": "absolute", "start": "2024-01-01", "end": "2025-12-31"},
            "granularity": "day",
        },
    )
    assert too_many_buckets.status_code == 422
    assert too_many_buckets.json()["error"]["code"] == "RANGE_TOO_LARGE"


def test_metrics_query_blocks_revenue_for_mixed_currency(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, _session, storage = metrics_client
    storage.objects[PARQUET_KEY] = parquet_from_csv(PHASE5_MIXED_CURRENCY_CSV)

    response = query(client)
    assert response.status_code == 200
    payload = response.json()
    by_metric = {result["metric"]: result for result in payload["metrics"]}
    assert by_metric["revenue"]["available"] is False
    assert by_metric["revenue"]["reason_code"] == "MIXED_CURRENCY"
    assert by_metric["average_order_value"]["reason_code"] == "MIXED_CURRENCY"
    assert by_metric["units_sold"]["value"] == 3.0
    assert by_metric["order_count"]["value"] == 2.0
    assert any(warning["code"] == "MIXED_CURRENCY" for warning in payload["warnings"])


def test_metrics_query_serializes_groups_series_and_comparison(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, _session, _storage = metrics_client
    response = query(
        client,
        {
            "metrics": ["revenue"],
            "compare": {
                "period_a": {"kind": "absolute", "start": "2026-01-01", "end": "2026-03-31"},
                "period_b": {"kind": "absolute", "start": "2026-04-01", "end": "2026-05-31"},
            },
            "group_by": "category",
            "contribution_metric": "revenue",
            "granularity": "month",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["date_range"]["start"] == "2026-04-01"
    assert payload["comparison"]["metrics"][0]["delta"] == -115.5
    assert payload["comparison"]["metrics"][0]["change_percent"] == -23.55
    contribution = payload["comparison"]["contribution"]
    assert contribution["suppressed"] is False
    assert contribution["threshold"] == 4.905
    items = {item["value"]: item for item in contribution["items"]}
    assert items["Hardware"]["status"] == "existing"
    assert items["Hardware"]["contribution_percent"] == 242.86
    assert items["Software"]["status"] == "new"
    assert payload["groups"][0]["dimension"] == "category"
    assert [item["value"] for item in payload["groups"][0]["items"]] == [
        "Hardware",
        "Software",
    ]
    assert [bucket["start"] for bucket in payload["series"][0]["buckets"]] == [
        "2026-04-01",
        "2026-05-01",
    ]


def test_repeated_queries_are_identical_and_each_is_persisted(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, session, _storage = metrics_client
    first = query(client).json()
    second = query(client).json()

    for payload in (first, second):
        payload.pop("result_id")
        payload.pop("computed_at")
    assert first == second
    stored = session.scalars(
        select(AnalysisResult).where(AnalysisResult.result_type == "metrics_query")
    ).all()
    assert len(stored) == 2


def test_metrics_request_validation_is_bounded(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, _session, _storage = metrics_client

    duplicate_metrics = query(client, {"metrics": ["revenue", "revenue"]})
    assert duplicate_metrics.status_code == 422
    assert duplicate_metrics.json()["error"]["code"] == "VALIDATION_ERROR"

    unknown_field = query(client, {"unexpected": True})
    assert unknown_field.status_code == 422

    contribution_without_comparison = query(client, {"contribution_metric": "revenue"})
    assert contribution_without_comparison.status_code == 422


def test_metrics_query_returns_zeros_for_an_empty_period(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, _session, _storage = metrics_client
    response = query(
        client,
        {
            "date_range": {
                "kind": "absolute",
                "start": "2025-01-01",
                "end": "2025-01-31",
            }
        },
    )

    assert response.status_code == 200
    payload = response.json()
    values = {result["metric"]: result for result in payload["metrics"]}
    assert values["revenue"]["value"] == 0.0
    assert values["units_sold"]["value"] == 0.0
    assert values["order_count"]["value"] == 0.0
    assert values["average_order_value"]["available"] is False
    assert values["average_order_value"]["reason_code"] == "ZERO_ORDERS"
    assert payload["date_range"]["start"] == "2025-01-01"


def test_metrics_query_supports_an_undated_dataset(
    metrics_client: tuple[TestClient, Session, MemoryStorage],
) -> None:
    client, session, storage = metrics_client
    undated_dataset_id = UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")
    undated_version_id = UUID("ffffffff-ffff-4fff-8fff-ffffffffffff")
    undated_key = "projects/sales/datasets/undated/derived/v1/data.parquet"
    session.add(
        Dataset(
            id=undated_dataset_id,
            project_id=PROJECT_ID,
            name="Undated sales",
            source_filename="undated.csv",
            original_storage_path="projects/sales/raw/undated/undated.csv",
            row_count=2,
            column_count=3,
            schema_json={"format": "csv"},
            column_mapping=mapping_to_json(
                ConfirmedMapping(
                    order_id="order_id",
                    revenue="revenue",
                    quantity="quantity",
                    unit_price="unit_price",
                ),
                CONFIRMED_AT,
            ),
        )
    )
    session.add(
        DatasetVersion(
            id=undated_version_id,
            dataset_id=undated_dataset_id,
            version=1,
            kind="raw",
            storage_path="projects/sales/raw/undated/undated.csv",
            parquet_storage_path=undated_key,
            row_count=2,
        )
    )
    storage.objects[undated_key] = parquet_from_csv(
        b"order_id,revenue,quantity,unit_price\nU-1,10.00,1,10.00\nU-2,20.00,2,10.00\n"
    )
    session.commit()

    response = query(client, dataset_id=undated_dataset_id)

    assert response.status_code == 200
    payload = response.json()
    assert payload["anchor_date"] is None
    assert payload["date_range"]["kind"] == "full"
    assert payload["date_range"]["start"] is None
    assert payload["date_range"]["end"] is None
    values = {result["metric"]: result["value"] for result in payload["metrics"]}
    assert values["revenue"] == 30.0
    assert values["units_sold"] == 3.0
    assert values["order_count"] == 2.0

    series = query(
        client,
        {"granularity": "month"},
        dataset_id=undated_dataset_id,
    )
    assert series.status_code == 422
    assert series.json()["error"]["code"] == "INVALID_PERIODS"
