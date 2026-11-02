"""Owner-scoped, formula-safe export tests."""

from __future__ import annotations

import csv
import hashlib
import hmac
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from io import BytesIO, StringIO
from time import time
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import jwt
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from app.config.settings import Settings, get_settings
from app.core.errors import ExportTooLargeError, StorageWriteError
from app.db.base import Base
from app.db.models import AnalysisResult, Dashboard, Dataset, DatasetVersion, Export, Project, Run
from app.db.repositories.exports import ExportRepository
from app.db.session import get_db_session
from app.main import create_app
from app.services.exports import build_csv_export
from app.services.storage import get_cleaned_storage, get_exports_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "export-api-test-secret-that-is-long-enough"
EXPORT_SECRET = "export-signing-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
DATASET_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
DATASET_B = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")
DATASET_NOT_READY = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccd")
VERSION_A1 = UUID("e1111111-1111-4111-8111-111111111111")
VERSION_A2 = UUID("e2222222-2222-4222-8222-222222222222")
VERSION_NOT_READY = UUID("e3333333-3333-4333-8333-333333333333")
VERSION_B1 = UUID("e4444444-4444-4444-8444-444444444444")
DASHBOARD_A = UUID("f1111111-1111-4111-8111-111111111111")
DASHBOARD_B = UUID("f2222222-2222-4222-8222-222222222222")
RESULT_A = UUID("a1111111-1111-4111-8111-111111111111")
PROFILE_RUN = UUID("a2222222-2222-4222-8222-222222222222")
PROFILE_RESULT = UUID("a3333333-3333-4333-8333-333333333333")
PARQUET_A1 = "projects/a/datasets/a/derived/v1/data.parquet"
PARQUET_A2 = "projects/a/datasets/a/derived/v2/data.parquet"
PARQUET_B1 = "projects/b/datasets/b/derived/v1/data.parquet"


class MemoryStorage:
    """Deterministic in-memory storage with a controllable write failure."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.fail_on_put = False

    def put(self, key: str, content: bytes, content_type: str) -> None:
        if self.fail_on_put:
            raise StorageWriteError()
        self.objects[key] = content
        self.content_types[key] = content_type

    def get(self, key: str) -> bytes:
        try:
            return self.objects[key]
        except KeyError as exc:
            raise StorageWriteError() from exc

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)
        self.content_types.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def metrics_payload() -> dict:
    return {
        "result_id": str(RESULT_A),
        "dataset_id": str(DATASET_A),
        "dataset_version_id": str(VERSION_A1),
        "dataset_version": 1,
        "version_kind": "raw",
        "row_count": 12,
        "metric_version": "1.0",
        "computed_at": None,
        "anchor_date": "2026-03-31",
        "date_range": {
            "kind": "full",
            "start": "2026-01-01",
            "end": "2026-03-31",
            "unit": None,
            "count": None,
            "offset": None,
        },
        "filters": [],
        "returns_policy": "net",
        "metrics": [
            {
                "metric": "revenue",
                "value": 865.5,
                "unit": "currency",
                "available": True,
                "reason_code": None,
                "reason": None,
            }
        ],
        "groups": [],
        "series": [],
        "comparison": None,
        "assumptions": ["Returns are net-included."],
        "warnings": [],
        "missing_fields": [],
    }


def profile_payload() -> dict:
    return {
        "profile_version": "1.0",
        "row_count": 120,
        "column_count": 3,
        "missing_value_count": 7,
        "missing_value_percent": 5.8,
        "duplicate_row_count": 2,
        "columns": [],
        "anomalies": [
            {
                "column": "revenue",
                "kind": "outlier_values",
                "count": 3,
                "message": "Three revenue values sit outside the interquartile range.",
            }
        ],
    }


def dashboard_spec() -> dict:
    return {
        "spec_version": 1,
        "widgets": [
            {
                "id": "revenue-kpi",
                "type": "kpi",
                "title": "Revenue",
                "result_id": str(RESULT_A),
                "metric": "revenue",
            }
        ],
    }


def parquet_bytes(table: pa.Table) -> bytes:
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    return output.getvalue()


def formula_table() -> pa.Table:
    return pa.table(
        {
            "=formula": pa.array(["=SUM(A1:A2)", "+1", None], type=pa.string()),
            "name": pa.array(["A, B", 'He said "hi"', "line\nbreak"], type=pa.string()),
            "unicode": pa.array(["café", "東京", None], type=pa.string()),
            "-profit": pa.array([-5.0, 2.5, None], type=pa.float64()),
            "@handle": pa.array(["@cmd", "+1", None], type=pa.string()),
        }
    )


@pytest.fixture
def export_client() -> Iterator[tuple[TestClient, Session, MemoryStorage, Settings]]:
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
        storage_backend="local",
        export_signing_secret=EXPORT_SECRET,
        signed_url_ttl_seconds=300,
        export_max_rows=200_000,
        export_max_mb=25,
    )
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings

    def override_db_session() -> Iterator[Session]:
        yield session

    application.dependency_overrides[get_db_session] = override_db_session
    application.dependency_overrides[get_cleaned_storage] = lambda: storage
    application.dependency_overrides[get_exports_storage] = lambda: storage

    session.add_all(
        [
            Project(id=PROJECT_A, owner_id=USER_A, name="Sales"),
            Project(id=PROJECT_B, owner_id=USER_B, name="Foreign"),
            Dataset(
                id=DATASET_A,
                project_id=PROJECT_A,
                name="Sales <img src=x onerror=alert(1)>",
                source_filename="sales.csv",
                original_storage_path="private/raw/a.csv",
            ),
            Dataset(
                id=DATASET_B,
                project_id=PROJECT_B,
                name="Foreign data",
                source_filename="foreign.csv",
                original_storage_path="private/raw/b.csv",
            ),
            Dataset(
                id=DATASET_NOT_READY,
                project_id=PROJECT_A,
                name="Awaiting cleaning",
                source_filename="pending.csv",
                original_storage_path="private/raw/pending.csv",
            ),
            DatasetVersion(
                id=VERSION_A1,
                dataset_id=DATASET_A,
                version=1,
                kind="raw",
                storage_path="private/raw/a.csv",
                parquet_storage_path=PARQUET_A1,
                row_count=3,
            ),
            DatasetVersion(
                id=VERSION_A2,
                dataset_id=DATASET_A,
                version=2,
                kind="cleaned",
                storage_path="private/cleaned/a.parquet",
                parquet_storage_path=PARQUET_A2,
                row_count=2,
            ),
            DatasetVersion(
                id=VERSION_NOT_READY,
                dataset_id=DATASET_NOT_READY,
                version=1,
                kind="cleaned",
                storage_path="private/cleaned/not-ready.parquet",
                parquet_storage_path=None,
                row_count=2,
            ),
            DatasetVersion(
                id=VERSION_B1,
                dataset_id=DATASET_B,
                version=1,
                kind="raw",
                storage_path="private/raw/b.csv",
                parquet_storage_path=PARQUET_B1,
                row_count=1,
            ),
            AnalysisResult(
                id=RESULT_A,
                dataset_id=DATASET_A,
                result_type="metrics_query",
                payload_json=metrics_payload(),
            ),
            Dashboard(
                id=DASHBOARD_A,
                project_id=PROJECT_A,
                dataset_id=DATASET_A,
                title="Executive revenue",
                spec_json=dashboard_spec(),
            ),
            Dashboard(
                id=DASHBOARD_B,
                project_id=PROJECT_B,
                dataset_id=DATASET_B,
                title="Foreign dashboard",
                spec_json={"spec_version": 1, "widgets": []},
            ),
        ]
    )
    storage.objects[PARQUET_A1] = parquet_bytes(formula_table())
    storage.objects[PARQUET_A2] = parquet_bytes(pa.table({"id": [1, 2], "value": ["v2-a", "v2-b"]}))
    storage.objects[PARQUET_B1] = parquet_bytes(pa.table({"id": [99], "value": ["b"]}))
    session.commit()

    run = Run(
        id=PROFILE_RUN,
        project_id=PROJECT_A,
        dataset_id=DATASET_A,
        run_type="profiling",
        status="succeeded",
    )
    session.add(run)
    session.flush()
    session.add(
        AnalysisResult(
            id=PROFILE_RESULT,
            run_id=run.id,
            dataset_id=DATASET_A,
            result_type="profile",
            payload_json=profile_payload(),
        )
    )
    session.commit()

    with TestClient(application) as client:
        yield client, session, storage, settings
    session.close()
    engine.dispose()


def create_export(
    client: TestClient,
    payload: dict,
    *,
    user_id: UUID = USER_A,
    project_id: UUID = PROJECT_A,
):
    return client.post(
        f"/api/v1/projects/{project_id}/exports",
        json=payload,
        headers=auth_header(user_id),
    )


def export_rows(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(Export)) or 0)


def test_csv_export_escapes_formula_cells_and_preserves_text(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, session, storage, _settings = export_client

    response = create_export(
        client,
        {"kind": "csv", "dataset_id": str(DATASET_A), "dataset_version_id": str(VERSION_A1)},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["kind"] == "csv"
    assert body["filename"].endswith("-v1.csv")
    assert body["content_type"].startswith("text/csv")
    assert body["download_url"].startswith(
        f"http://testserver/api/v1/exports/{body['id']}/download?"
    )
    assert "storage_path" not in response.text
    assert "projects/" not in response.text
    assert EXPORT_SECRET not in response.text
    assert export_rows(session) == 1
    assert len([key for key in storage.objects if "/exports/" in key]) == 1

    expires_at = datetime.fromisoformat(body["expires_at"])
    assert datetime.now(UTC) < expires_at <= datetime.now(UTC) + timedelta(seconds=305)

    download = client.get(body["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")
    assert body["filename"] in download.headers["content-disposition"]
    assert download.headers["cache-control"] == "private, no-store"

    text = download.content.decode("utf-8")
    assert "'=formula" in text
    assert "'=SUM(A1:A2)" in text
    assert "'+1" in text
    assert "'-5.0" in text
    assert "'@cmd" in text

    rows = list(csv.reader(StringIO(text, newline="")))
    assert rows[0] == ["'=formula", "name", "unicode", "'-profit", "'@handle"]
    assert rows[1][1] == "A, B"
    assert rows[2][1] == 'He said "hi"'
    assert rows[3][1] == "line\nbreak"
    assert rows[1][2] == "café"
    assert rows[2][2] == "東京"
    assert rows[3][0] == ""
    assert rows[3][3] == ""


def test_csv_export_uses_latest_version_by_default(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, _session, _storage, _settings = export_client

    response = create_export(client, {"kind": "csv", "dataset_id": str(DATASET_A)})

    assert response.status_code == 201
    body = response.json()
    assert body["filename"].endswith("-v2.csv")
    download = client.get(body["download_url"])
    assert download.status_code == 200
    assert "v2-a" in download.content.decode("utf-8")


def test_report_export_escapes_html_and_contains_only_persisted_values(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, _session, _storage, _settings = export_client

    response = create_export(client, {"kind": "report", "dashboard_id": str(DASHBOARD_A)})

    assert response.status_code == 201
    body = response.json()
    assert body["kind"] == "report"
    assert body["filename"].endswith("-report.html")
    assert body["content_type"].startswith("text/html")
    assert "storage_path" not in response.text
    assert "projects/" not in response.text

    download = client.get(body["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/html")
    text = download.content.decode("utf-8")
    assert "Executive revenue" in text
    assert "865.5" in text
    assert "Returns are net-included." in text
    assert "Status:</strong> Unavailable" in text
    assert "No completed analysis with verified recommendations" in text
    assert "advisory only" in text
    assert "v1" in text
    assert "1.0" in text
    assert "Sales &lt;img src=x onerror=alert(1)&gt;" in text
    assert "<img" not in text
    assert "<script" not in text
    assert "http://" not in text
    assert "https://" not in text
    for forbidden in ("Tier-1", "Confidence", "Suggested Action", "Observed Fact"):
        assert forbidden not in text


def test_exports_are_owner_scoped_and_missing_exports_are_safe(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, _session, _storage, _settings = export_client
    created = create_export(client, {"kind": "report", "dashboard_id": str(DASHBOARD_A)})
    assert created.status_code == 201
    export_id = created.json()["id"]

    foreign = client.get(f"/api/v1/exports/{export_id}", headers=auth_header(USER_B))
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "EXPORT_NOT_FOUND"

    missing = client.get(
        "/api/v1/exports/eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
        headers=auth_header(),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "EXPORT_NOT_FOUND"

    foreign_dashboard = create_export(
        client,
        {"kind": "report", "dashboard_id": str(DASHBOARD_B)},
    )
    assert foreign_dashboard.status_code == 404
    assert foreign_dashboard.json()["error"]["code"] == "DASHBOARD_NOT_FOUND"

    foreign_dataset = create_export(client, {"kind": "csv", "dataset_id": str(DATASET_B)})
    assert foreign_dataset.status_code == 404
    assert foreign_dataset.json()["error"]["code"] == "DATASET_NOT_FOUND"

    foreign_project = create_export(
        client,
        {"kind": "report", "dashboard_id": str(DASHBOARD_A)},
        project_id=PROJECT_B,
    )
    assert foreign_project.status_code == 404
    assert foreign_project.json()["error"]["code"] == "PROJECT_NOT_FOUND"

    foreign_version = create_export(
        client,
        {"kind": "csv", "dataset_id": str(DATASET_A), "dataset_version_id": str(VERSION_B1)},
    )
    assert foreign_version.status_code == 404
    assert foreign_version.json()["error"]["code"] == "DATASET_VERSION_NOT_FOUND"


def test_get_export_refreshes_expiry_and_rejects_missing_objects(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session, storage, _settings = export_client
    created = create_export(client, {"kind": "csv", "dataset_id": str(DATASET_A)})
    assert created.status_code == 201
    body = created.json()
    row = session.get(Export, UUID(body["id"]))
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    session.commit()

    monkeypatch.setattr("app.services.storage.time.time", lambda: time() + 10)
    refreshed = client.get(f"/api/v1/exports/{body['id']}", headers=auth_header())
    assert refreshed.status_code == 200
    refreshed_body = refreshed.json()
    assert refreshed_body["download_url"] != body["download_url"]
    assert datetime.fromisoformat(refreshed_body["expires_at"]) > datetime.now(UTC)

    session.refresh(row)
    assert row.expires_at is not None

    storage.delete(row.storage_path)
    missing_object = client.get(f"/api/v1/exports/{body['id']}", headers=auth_header())
    assert missing_object.status_code == 404
    assert missing_object.json()["error"]["code"] == "EXPORT_NOT_FOUND"


def test_download_link_rejects_tampered_and_expired_tokens(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, session, _storage, _settings = export_client
    created = create_export(client, {"kind": "csv", "dataset_id": str(DATASET_A)})
    assert created.status_code == 201
    body = created.json()
    parsed = urlparse(body["download_url"])
    query = parse_qs(parsed.query)
    expires = int(query["expires"][0])
    signature = query["signature"][0]

    tampered = client.get(f"{parsed.path}?expires={expires}&signature={'0' * len(signature)}")
    assert tampered.status_code == 403
    assert tampered.json()["error"]["code"] == "EXPORT_LINK_INVALID"

    shifted_expiry = client.get(f"{parsed.path}?expires={expires + 60}&signature={signature}")
    assert shifted_expiry.status_code == 403
    assert shifted_expiry.json()["error"]["code"] == "EXPORT_LINK_INVALID"

    row = session.get(Export, UUID(body["id"]))
    assert row is not None
    expired_at = int(time()) - 1
    expired_signature = hmac.new(
        EXPORT_SECRET.encode(),
        f"{body['id']}:{expired_at}:{row.storage_path}".encode(),
        hashlib.sha256,
    ).hexdigest()
    expired = client.get(f"{parsed.path}?expires={expired_at}&signature={expired_signature}")
    assert expired.status_code == 403
    assert expired.json()["error"]["code"] == "EXPORT_LINK_INVALID"

    unknown = client.get(
        f"/api/v1/exports/eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee/download"
        f"?expires={expires}&signature={signature}"
    )
    assert unknown.status_code == 403
    assert unknown.json()["error"]["code"] == "EXPORT_LINK_INVALID"


def test_phase6_gate_export_routes_require_a_valid_token(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, _session, _storage, _settings = export_client
    created = create_export(client, {"kind": "report", "dashboard_id": str(DASHBOARD_A)})
    assert created.status_code == 201
    export_id = created.json()["id"]

    no_auth_create = client.post(
        f"/api/v1/projects/{PROJECT_A}/exports",
        json={"kind": "report", "dashboard_id": str(DASHBOARD_A)},
    )
    no_auth_get = client.get(f"/api/v1/exports/{export_id}")

    for response in (no_auth_create, no_auth_get):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_REQUIRED"
        assert "Traceback" not in response.text


def test_phase6_gate_csv_formula_escaping_and_signed_url_expiry(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Phase 6 gate: formula-safe CSV and an expiring private capability URL."""

    client, _session, _storage, _settings = export_client
    created = create_export(
        client,
        {
            "kind": "csv",
            "dataset_id": str(DATASET_A),
            "dataset_version_id": str(VERSION_A1),
        },
    )
    assert created.status_code == 201
    body = created.json()

    download = client.get(body["download_url"])
    assert download.status_code == 200
    text = download.content.decode("utf-8")
    rows = list(csv.reader(StringIO(text, newline="")))
    assert rows[0] == ["'=formula", "name", "unicode", "'-profit", "'@handle"]
    assert rows[1][0] == "'=SUM(A1:A2)"
    assert rows[2][0] == "'+1"
    assert rows[1][3] == "'-5.0"
    assert rows[1][4] == "'@cmd"

    parsed = urlparse(body["download_url"])
    expires = int(parse_qs(parsed.query)["expires"][0])
    monkeypatch.setattr(
        "app.api.endpoints.exports.time.time",
        lambda: expires + 1,
    )
    expired = client.get(body["download_url"])
    assert expired.status_code == 403
    assert expired.json()["error"]["code"] == "EXPORT_LINK_INVALID"

    for forbidden in (EXPORT_SECRET, "storage_path", "projects/", ".data", "/private/"):
        assert forbidden not in created.text


def test_failed_object_write_leaves_no_export_row_or_object(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, session, storage, _settings = export_client
    storage.fail_on_put = True

    response = create_export(client, {"kind": "csv", "dataset_id": str(DATASET_A)})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "EXPORT_STORAGE_FAILED"
    assert export_rows(session) == 0
    assert not [key for key in storage.objects if "/exports/" in key]


def test_database_failure_after_write_cleans_up_object(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session, storage, _settings = export_client

    def fail_create(*args, **kwargs):
        del args, kwargs
        raise SQLAlchemyError("database unavailable")

    monkeypatch.setattr(ExportRepository, "create", staticmethod(fail_create))

    response = create_export(client, {"kind": "csv", "dataset_id": str(DATASET_A)})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "EXPORT_PERSISTENCE_FAILED"
    assert export_rows(session) == 0
    assert not [key for key in storage.objects if "/exports/" in key]


def test_row_cap_rejects_large_export_without_side_effects(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, session, storage, settings = export_client
    settings.export_max_rows = 2

    response = create_export(
        client,
        {"kind": "csv", "dataset_id": str(DATASET_A), "dataset_version_id": str(VERSION_A1)},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "EXPORT_TOO_LARGE"
    assert export_rows(session) == 0
    assert storage.objects.keys() == {PARQUET_A1, PARQUET_A2, PARQUET_B1}


def test_csv_byte_cap_is_enforced() -> None:
    table = pa.table({"text": ["x" * (1024 * 1024 + 1)]})
    settings = Settings(_env_file=None, export_max_mb=1)

    with pytest.raises(ExportTooLargeError):
        build_csv_export(parquet_bytes(table), settings)


def test_invalid_export_selections_are_rejected(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
) -> None:
    client, _session, _storage, _settings = export_client

    missing_dataset = create_export(client, {"kind": "csv"})
    assert missing_dataset.status_code == 400
    assert missing_dataset.json()["error"]["code"] == "EXPORT_INVALID_REQUEST"

    missing_dashboard = create_export(client, {"kind": "report"})
    assert missing_dashboard.status_code == 400
    assert missing_dashboard.json()["error"]["code"] == "EXPORT_INVALID_REQUEST"

    mixed_csv = create_export(
        client,
        {"kind": "csv", "dataset_id": str(DATASET_A), "dashboard_id": str(DASHBOARD_A)},
    )
    assert mixed_csv.status_code == 400
    assert mixed_csv.json()["error"]["code"] == "EXPORT_INVALID_REQUEST"

    mixed_report = create_export(
        client,
        {"kind": "report", "dashboard_id": str(DASHBOARD_A), "dataset_id": str(DATASET_A)},
    )
    assert mixed_report.status_code == 400
    assert mixed_report.json()["error"]["code"] == "EXPORT_INVALID_REQUEST"

    unsupported = create_export(client, {"kind": "excel"})
    assert unsupported.status_code == 422
    assert unsupported.json()["error"]["code"] == "VALIDATION_ERROR"

    not_ready = create_export(
        client,
        {
            "kind": "csv",
            "dataset_id": str(DATASET_NOT_READY),
            "dataset_version_id": str(VERSION_NOT_READY),
        },
    )
    assert not_ready.status_code == 409
    assert not_ready.json()["error"]["code"] == "DATASET_NOT_READY"


def test_export_responses_and_logs_do_not_expose_paths_or_secrets(
    export_client: tuple[TestClient, Session, MemoryStorage, Settings],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _session, _storage, _settings = export_client
    caplog.set_level("DEBUG")

    created = create_export(client, {"kind": "report", "dashboard_id": str(DASHBOARD_A)})
    assert created.status_code == 201
    body = created.json()
    downloaded = client.get(body["download_url"])
    assert downloaded.status_code == 200

    serialized = created.text + downloaded.text
    for forbidden in (
        EXPORT_SECRET,
        "storage_path",
        "projects/",
        ".data",
        "/private/",
        "service_role",
    ):
        assert forbidden not in serialized
    for forbidden in (
        EXPORT_SECRET,
        PARQUET_A1,
        PARQUET_A2,
        "storage_path",
        ".data",
        "/private/",
        "service_role",
    ):
        assert forbidden not in caplog.text
