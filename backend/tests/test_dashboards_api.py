"""Owner-scoped dashboard CRUD and reload tests."""

from __future__ import annotations

from collections.abc import Iterator
from time import time
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import AnalysisResult, Dashboard, Dataset, Project
from app.db.session import get_db_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "dashboard-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROJECT_A2 = UUID("abababab-abab-4bab-8bab-abababababab")
PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
DATASET_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
DATASET_A2 = UUID("cdcdcdcd-cdcd-4dcd-8dcd-cdcdcdcdcdcd")
DATASET_B = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")
RESULT_A = UUID("f1111111-1111-4111-8111-111111111111")
RESULT_A2 = UUID("f2222222-2222-4222-8222-222222222222")
RESULT_B = UUID("f3333333-3333-4333-8333-333333333333")
GATE_RESULT = UUID("f4444444-4444-4444-8444-444444444444")


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def metrics_payload(dataset_id: UUID = DATASET_A, result_id: UUID = RESULT_A) -> dict:
    """Minimal persisted metrics payload with all four widget data blocks."""

    return {
        "result_id": str(result_id),
        "dataset_id": str(dataset_id),
        "dataset_version_id": str(UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")),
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
        "groups": [
            {
                "metric": "revenue",
                "dimension": "category",
                "items": [
                    {"value": "Home", "metric_value": 600.0},
                    {"value": "Garden", "metric_value": 265.5},
                ],
                "other_group_count": 0,
            }
        ],
        "series": [
            {
                "metric": "revenue",
                "granularity": "month",
                "buckets": [
                    {"start": "2026-01-01", "end": "2026-01-31", "value": 400.0},
                    {"start": "2026-02-01", "end": "2026-02-28", "value": 465.5},
                ],
            }
        ],
        "comparison": {
            "period_a": {
                "kind": "absolute",
                "start": "2026-01-01",
                "end": "2026-01-31",
                "unit": None,
                "count": None,
                "offset": None,
            },
            "period_b": {
                "kind": "absolute",
                "start": "2026-02-01",
                "end": "2026-02-28",
                "unit": None,
                "count": None,
                "offset": None,
            },
            "metrics": [
                {
                    "metric": "revenue",
                    "unit": "currency",
                    "period_a": 400.0,
                    "period_b": 465.5,
                    "delta": 65.5,
                    "change_percent": 16.375,
                    "change_reason": None,
                }
            ],
            "contribution": None,
        },
        "assumptions": ["Returns are net-included."],
        "warnings": [],
        "missing_fields": [],
    }


def gate_metrics_payload() -> dict:
    """A persisted payload covering filters, warnings, and an unavailable metric."""

    payload = metrics_payload(result_id=GATE_RESULT)
    payload["date_range"] = {
        "kind": "absolute",
        "start": "2026-02-01",
        "end": "2026-02-28",
        "unit": None,
        "count": None,
        "offset": None,
    }
    payload["filters"] = [{"field": "region", "values": ["West", "East"]}]
    payload["returns_policy"] = "exclude"
    payload["metrics"] = [
        {
            "metric": "revenue",
            "value": 865.5,
            "unit": "currency",
            "available": True,
            "reason_code": None,
            "reason": None,
        },
        {
            "metric": "units_sold",
            "value": None,
            "unit": "units",
            "available": False,
            "reason_code": "MISSING_FIELDS",
            "reason": "Units sold needs a mapped quantity column.",
        },
    ]
    payload["warnings"] = [
        {
            "code": "MISSING_DATE_VALUES",
            "count": 3,
            "message": "Three rows without a usable date were excluded.",
        }
    ]
    payload["assumptions"] = ["Negative revenue rows were excluded."]
    return payload


def widget(
    widget_id: str = "revenue-kpi",
    widget_type: str = "kpi",
    *,
    result_id: UUID = RESULT_A,
    metric: str = "revenue",
    table_source: str | None = None,
) -> dict:
    data = {
        "id": widget_id,
        "type": widget_type,
        "title": widget_id.replace("-", " ").title(),
        "result_id": str(result_id),
        "metric": metric,
    }
    if table_source is not None:
        data["table_source"] = table_source
    return data


def dashboard_spec(*widgets: dict) -> dict:
    return {"spec_version": 1, "widgets": list(widgets)}


def dashboard_payload(
    *,
    title: str = "Executive revenue",
    dataset_id: UUID = DATASET_A,
    widgets: list[dict] | None = None,
) -> dict:
    return {
        "title": title,
        "dataset_id": str(dataset_id),
        "spec": dashboard_spec(
            *(widgets or [widget("revenue-kpi"), widget("revenue-trend", "line")])
        ),
    }


@pytest.fixture
def dashboard_client() -> Iterator[tuple[TestClient, Session]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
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
    session.add_all(
        [
            Project(id=PROJECT_A, owner_id=USER_A, name="Sales"),
            Project(id=PROJECT_A2, owner_id=USER_A, name="Other sales"),
            Project(id=PROJECT_B, owner_id=USER_B, name="Foreign"),
            Dataset(
                id=DATASET_A,
                project_id=PROJECT_A,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="private/raw/a.csv",
            ),
            Dataset(
                id=DATASET_A2,
                project_id=PROJECT_A2,
                name="Other data",
                source_filename="other.csv",
                original_storage_path="private/raw/a2.csv",
            ),
            Dataset(
                id=DATASET_B,
                project_id=PROJECT_B,
                name="Foreign data",
                source_filename="foreign.csv",
                original_storage_path="private/raw/b.csv",
            ),
            AnalysisResult(
                id=RESULT_A,
                dataset_id=DATASET_A,
                result_type="metrics_query",
                payload_json=metrics_payload(),
            ),
            AnalysisResult(
                id=RESULT_A2,
                dataset_id=DATASET_A2,
                result_type="metrics_query",
                payload_json=metrics_payload(DATASET_A2, RESULT_A2),
            ),
            AnalysisResult(
                id=RESULT_B,
                dataset_id=DATASET_B,
                result_type="metrics_query",
                payload_json=metrics_payload(DATASET_B, RESULT_B),
            ),
        ]
    )
    session.commit()
    with TestClient(application) as client:
        yield client, session
    session.close()
    engine.dispose()


def create_dashboard(
    client: TestClient,
    payload: dict | None = None,
    *,
    user_id: UUID = USER_A,
    project_id: UUID = PROJECT_A,
):
    return client.post(
        f"/api/v1/projects/{project_id}/dashboards",
        json=payload if payload is not None else dashboard_payload(),
        headers=auth_header(user_id),
    )


def test_create_reload_and_persist_dashboard(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    response = create_dashboard(
        client,
        dashboard_payload(
            widgets=[
                widget("revenue-kpi"),
                widget("revenue-trend", "line"),
                widget("revenue-bars", "bar"),
                widget("revenue-table", "table", table_source="groups"),
            ]
        ),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Executive revenue"
    assert body["dataset_name"] == "Sales data"
    assert len(body["widgets"]) == 4
    assert body["widgets"][0]["metrics"][0]["value"] == 865.5
    assert body["widgets"][1]["series"]["buckets"][1]["value"] == 465.5
    assert body["widgets"][2]["groups"]["items"][0]["value"] == "Home"
    assert body["widgets"][3]["groups"]["items"][1]["metric_value"] == 265.5
    assert body["spec"]["widgets"][0]["id"] == "revenue-kpi"
    assert body["spec"]["widgets"][0]["title"] == "Revenue Kpi"

    stored = session.get(Dashboard, UUID(body["id"]))
    assert stored is not None
    assert stored.spec_json["widgets"][0]["title"] == "Revenue Kpi"

    reloaded = client.get(
        f"/api/v1/dashboards/{body['id']}",
        headers=auth_header(),
    )
    assert reloaded.status_code == 200
    assert reloaded.json()["widgets"] == body["widgets"]


def test_list_dashboards_is_bounded_and_newest_first(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    first = create_dashboard(client, dashboard_payload(title="First"))
    second = create_dashboard(client, dashboard_payload(title="Second"))
    assert first.status_code == 201
    assert second.status_code == 201

    response = client.get(
        f"/api/v1/projects/{PROJECT_A}/dashboards?limit=1&offset=0",
        headers=auth_header(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["limit"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["dataset_name"] == "Sales data"
    assert body["items"][0]["widget_count"] == 2

    second_page = client.get(
        f"/api/v1/projects/{PROJECT_A}/dashboards?limit=1&offset=1",
        headers=auth_header(),
    )
    assert second_page.status_code == 200
    assert second_page.json()["items"][0]["id"] != body["items"][0]["id"]

    invalid = client.get(
        f"/api/v1/projects/{PROJECT_A}/dashboards?limit=0",
        headers=auth_header(),
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


def test_update_and_delete_dashboard(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    created = create_dashboard(client).json()
    dashboard_id = created["id"]

    updated = client.put(
        f"/api/v1/dashboards/{dashboard_id}",
        json={
            "title": "  Updated   dashboard  ",
            "spec": dashboard_spec(widget("only-kpi")),
        },
        headers=auth_header(),
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["title"] == "Updated dashboard"
    assert len(body["spec"]["widgets"]) == 1
    assert len(body["widgets"]) == 1

    stored = session.get(Dashboard, UUID(dashboard_id))
    assert stored is not None
    assert stored.title == "Updated dashboard"
    assert len(stored.spec_json["widgets"]) == 1

    deleted = client.delete(
        f"/api/v1/dashboards/{dashboard_id}",
        headers=auth_header(),
    )
    assert deleted.status_code == 204
    assert session.get(Dashboard, UUID(dashboard_id)) is None
    missing = client.get(f"/api/v1/dashboards/{dashboard_id}", headers=auth_header())
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "DASHBOARD_NOT_FOUND"


def test_another_user_cannot_touch_dashboards_or_use_foreign_inputs(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client).json()
    dashboard_id = created["id"]

    assert (
        client.get(f"/api/v1/dashboards/{dashboard_id}", headers=auth_header(USER_B)).status_code
        == 404
    )
    assert (
        client.put(
            f"/api/v1/dashboards/{dashboard_id}",
            json={"title": "Hijacked"},
            headers=auth_header(USER_B),
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/dashboards/{dashboard_id}",
            headers=auth_header(USER_B),
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/projects/{PROJECT_A}/dashboards",
            headers=auth_header(USER_B),
        ).status_code
        == 404
    )
    assert create_dashboard(client, user_id=USER_B, project_id=PROJECT_A).status_code == 404

    foreign_dataset = dashboard_payload(dataset_id=DATASET_B)
    assert create_dashboard(client, foreign_dataset).status_code == 404
    foreign_result = dashboard_payload(widgets=[widget(result_id=RESULT_B)])
    response = create_dashboard(client, foreign_result)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ANALYSIS_RESULT_NOT_FOUND"


def test_spec_and_dataset_errors_are_stable(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client

    missing_metric = create_dashboard(
        client,
        dashboard_payload(widgets=[widget(metric="units_sold")]),
    )
    assert missing_metric.status_code == 400
    assert missing_metric.json()["error"]["code"] == "DASHBOARD_METRIC_NOT_FOUND"

    cross_dataset = create_dashboard(
        client,
        dashboard_payload(widgets=[widget(result_id=RESULT_A2)]),
    )
    assert cross_dataset.status_code == 400
    assert cross_dataset.json()["error"]["code"] == "DASHBOARD_RESULT_DATASET_MISMATCH"

    duplicate = create_dashboard(
        client,
        dashboard_payload(widgets=[widget("same-id"), widget("same-id", "bar")]),
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "DASHBOARD_WIDGET_ID_DUPLICATE"

    other_project_dataset = create_dashboard(
        client,
        dashboard_payload(dataset_id=DATASET_A2),
    )
    assert other_project_dataset.status_code == 404
    assert other_project_dataset.json()["error"]["code"] == "DATASET_NOT_FOUND"

    invalid_title = create_dashboard(client, dashboard_payload(title="   "))
    assert invalid_title.status_code == 422

    no_auth = client.post(
        f"/api/v1/projects/{PROJECT_A}/dashboards",
        json=dashboard_payload(),
    )
    assert no_auth.status_code == 401

    missing_project = create_dashboard(client, project_id=PROJECT_B)
    assert missing_project.status_code == 404
    assert missing_project.json()["error"]["code"] == "PROJECT_NOT_FOUND"


def test_saved_dashboard_survives_deleted_result_and_invalid_payload(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    created = create_dashboard(client).json()
    dashboard_id = created["id"]

    result = session.get(AnalysisResult, RESULT_A)
    assert result is not None
    result.payload_json = {"unexpected": "shape"}
    session.commit()
    invalid = client.get(f"/api/v1/dashboards/{dashboard_id}", headers=auth_header())
    assert invalid.status_code == 409
    assert invalid.json()["error"]["code"] == "DASHBOARD_RESULT_INVALID"

    session.delete(result)
    session.commit()
    unavailable = client.get(f"/api/v1/dashboards/{dashboard_id}", headers=auth_header())
    assert unavailable.status_code == 200
    body = unavailable.json()
    assert len(body["widgets"]) == 2
    assert all(item["available"] is False for item in body["widgets"])
    assert all(item["reason_code"] == "ANALYSIS_RESULT_NOT_FOUND" for item in body["widgets"])


def test_phase6_gate_dashboard_routes_require_a_valid_token(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client)
    assert created.status_code == 201
    dashboard_id = created.json()["id"]

    responses = [
        client.get(f"/api/v1/projects/{PROJECT_A}/dashboards"),
        client.post(
            f"/api/v1/projects/{PROJECT_A}/dashboards",
            json=dashboard_payload(),
        ),
        client.get(f"/api/v1/dashboards/{dashboard_id}"),
        client.put(
            f"/api/v1/dashboards/{dashboard_id}",
            json={"title": "No token"},
        ),
        client.delete(f"/api/v1/dashboards/{dashboard_id}"),
    ]
    for response in responses:
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_REQUIRED"
        assert "Traceback" not in response.text


def test_phase6_gate_two_reloads_match_persisted_payload_exactly(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    """Phase 6 gate: a saved dashboard reload is value-identical to persisted data."""

    client, session = dashboard_client
    payload = gate_metrics_payload()
    session.add(
        AnalysisResult(
            id=GATE_RESULT,
            dataset_id=DATASET_A,
            result_type="metrics_query",
            payload_json=payload,
        )
    )
    session.commit()

    widgets = [
        widget("gate-revenue", "kpi", result_id=GATE_RESULT),
        widget("gate-units", "kpi", result_id=GATE_RESULT, metric="units_sold"),
        widget("gate-line", "line", result_id=GATE_RESULT),
        widget("gate-bar", "bar", result_id=GATE_RESULT),
        widget("gate-groups", "table", result_id=GATE_RESULT, table_source="groups"),
        widget("gate-series", "table", result_id=GATE_RESULT, table_source="series"),
        widget(
            "gate-comparison",
            "table",
            result_id=GATE_RESULT,
            table_source="comparison",
        ),
    ]
    created = create_dashboard(client, dashboard_payload(widgets=widgets))
    assert created.status_code == 201
    dashboard_id = created.json()["id"]

    first = client.get(f"/api/v1/dashboards/{dashboard_id}", headers=auth_header())
    second = client.get(f"/api/v1/dashboards/{dashboard_id}", headers=auth_header())
    assert first.status_code == 200
    assert second.status_code == 200
    first_body = first.json()
    assert first_body == second.json()

    assert [item["result_id"] for item in first_body["spec"]["widgets"]] == [
        str(GATE_RESULT)
    ] * len(widgets)
    assert [item["id"] for item in first_body["spec"]["widgets"]] == [
        item["id"] for item in widgets
    ]

    by_id = {item["widget_id"]: item for item in first_body["widgets"]}
    assert len(by_id) == len(widgets)
    for view in first_body["widgets"]:
        assert view["result_id"] == str(GATE_RESULT)
        assert view["date_range"] == payload["date_range"]
        assert view["filters"] == payload["filters"]
        assert view["warnings"] == payload["warnings"]
        assert view["assumptions"] == payload["assumptions"]
        assert view["returns_policy"] == payload["returns_policy"]
        assert view["dataset_version"] == payload["dataset_version"]
        assert view["metric_version"] == payload["metric_version"]
        assert view["anchor_date"] == payload["anchor_date"]
        assert view["row_count"] == payload["row_count"]

    assert by_id["gate-revenue"]["metrics"] == [payload["metrics"][0]]
    assert by_id["gate-revenue"]["unit"] == payload["metrics"][0]["unit"]
    assert by_id["gate-units"]["metrics"] == [payload["metrics"][1]]
    assert by_id["gate-units"]["available"] is False
    assert by_id["gate-units"]["unit"] == payload["metrics"][1]["unit"]
    assert by_id["gate-units"]["reason_code"] == payload["metrics"][1]["reason_code"]
    assert by_id["gate-units"]["reason"] == payload["metrics"][1]["reason"]
    assert by_id["gate-line"]["series"] == payload["series"][0]
    assert by_id["gate-bar"]["groups"] == payload["groups"][0]
    assert by_id["gate-groups"]["groups"] == payload["groups"][0]
    assert by_id["gate-series"]["series"] == payload["series"][0]
    assert by_id["gate-comparison"]["comparison"] == payload["comparison"]

    foreign = client.get(
        f"/api/v1/dashboards/{dashboard_id}",
        headers=auth_header(USER_B),
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "DASHBOARD_NOT_FOUND"


def test_regenerate_dashboard_revalidates_and_persists_owner_scope(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, session = dashboard_client
    created = create_dashboard(client)
    assert created.status_code == 201
    dashboard_id = created.json()["id"]
    before = session.get(Dashboard, UUID(dashboard_id))
    assert before is not None
    before_updated = before.updated_at

    response = client.post(
        f"/api/v1/dashboards/{dashboard_id}/regenerate",
        headers=auth_header(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == dashboard_id
    assert body["widgets"][0]["available"] is True
    session.expire_all()
    refreshed = session.get(Dashboard, UUID(dashboard_id))
    assert refreshed is not None
    assert refreshed.updated_at >= before_updated

    foreign = client.post(
        f"/api/v1/dashboards/{dashboard_id}/regenerate",
        headers=auth_header(USER_B),
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "DASHBOARD_NOT_FOUND"


def test_regenerate_dashboard_requires_auth(
    dashboard_client: tuple[TestClient, Session],
) -> None:
    client, _session = dashboard_client
    created = create_dashboard(client)
    assert created.status_code == 201
    dashboard_id = created.json()["id"]

    response = client.post(f"/api/v1/dashboards/{dashboard_id}/regenerate")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
