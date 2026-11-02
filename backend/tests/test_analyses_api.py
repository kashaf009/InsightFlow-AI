"""Owner-scoped analysis API, persistence, and redaction tests."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import AgentEvent, AnalysisResult, Dataset, DatasetVersion, Project, Run
from app.db.repositories.agent_events import sanitize_event_json
from app.db.session import get_db_session
from app.main import create_app
from app.schemas.mapping import ConfirmedMapping
from app.services import analysis_tasks
from app.services.llm import LLMCompletion, LLMTransportError
from app.services.mapping import mapping_to_json
from app.services.storage import get_cleaned_storage
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from phase5_fixtures import PHASE5_MAPPING, PHASE5_SALES_CSV
from test_agent_orchestrator import (
    DATASET_A,
    DATASET_B,
    MemoryStorage,
    ScriptedLLM,
    grounded_answer,
    needs_input_plan,
    parquet_from_csv,
    plan,
    step,
)

TEST_SECRET = "analysis-api-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_A = UUID("e1111111-1111-4111-8111-111111111111")
PARQUET_A = "projects/a/datasets/data/derived/v1/data.parquet"
DATASET_NOT_READY = UUID("c9c9c9c9-c9c9-4c9c-8c9c-c9c9c9c9c9c9")
VERSION_NOT_READY = UUID("e9e9e9e9-e9e9-4e9e-8e9e-e9e9e9e9e9e9")
CONFIRMED_AT = "2026-10-30T10:00:00+00:00"
SECRET_TEXT = "sk-live-should-never-appear"


class ScriptedProvider:
    """A patchable provider factory with one scripted client per analysis."""

    def __init__(self) -> None:
        self.responses: list[dict[str, Any] | Callable[[str], dict[str, Any]]] = []
        self.failure: Exception | None = None
        self.instances: list[ScriptedLLM] = []

    def build(self, settings: Settings) -> ScriptedLLM:
        del settings
        client = ScriptedLLM([] if self.failure is not None else self.responses)
        if self.failure is not None:
            client.complete_json = _raiser(self.failure)  # type: ignore[method-assign]
        self.instances.append(client)
        return client


def _raiser(error: Exception) -> Callable[..., LLMCompletion]:
    def raise_error(**kwargs: Any) -> LLMCompletion:
        del kwargs
        raise error

    return raise_error


def auth_header(user_id: UUID = USER_A) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": _expiry()},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def _expiry() -> int:
    from time import time

    return int(time()) + 300


@pytest.fixture
def analysis_env(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, MemoryStorage, ScriptedProvider]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    storage = MemoryStorage()
    storage.objects[PARQUET_A] = parquet_from_csv(PHASE5_SALES_CSV)
    provider = ScriptedProvider()
    monkeypatch.setattr(analysis_tasks, "get_engine", lambda database_url: engine)
    monkeypatch.setattr(analysis_tasks, "build_llm_client", provider.build)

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
            Project(id=PROJECT_A, owner_id=USER_A, name="Sales"),
            Project(id=PROJECT_B, owner_id=USER_B, name="Foreign"),
            Dataset(
                id=DATASET_A,
                project_id=PROJECT_A,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="private/raw/a.csv",
                row_count=12,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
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
                name="Preparing data",
                source_filename="preparing.csv",
                original_storage_path="private/raw/c.csv",
            ),
            DatasetVersion(
                id=VERSION_A,
                dataset_id=DATASET_A,
                version=1,
                kind="raw",
                storage_path="private/raw/a.csv",
                parquet_storage_path=PARQUET_A,
                row_count=12,
            ),
            DatasetVersion(
                id=VERSION_NOT_READY,
                dataset_id=DATASET_NOT_READY,
                version=1,
                kind="raw",
                storage_path="private/raw/c.csv",
                parquet_storage_path=None,
                row_count=None,
            ),
        ]
    )
    session.commit()

    with TestClient(application) as client:
        yield client, session, storage, provider
    session.close()
    engine.dispose()


def create_analysis(
    client: TestClient,
    *,
    dataset_id: UUID = DATASET_A,
    request_text: str = "What was total revenue?",
    user_id: UUID = USER_A,
    version_id: UUID | None = None,
):
    payload: dict[str, Any] = {"request_text": request_text}
    if version_id is not None:
        payload["version_id"] = str(version_id)
    return client.post(
        f"/api/v1/datasets/{dataset_id}/analyses",
        json=payload,
        headers=auth_header(user_id),
    )


def get_analysis(
    client: TestClient,
    analysis_id: str,
    *,
    user_id: UUID = USER_A,
):
    return client.get(
        f"/api/v1/analyses/{analysis_id}",
        headers=auth_header(user_id),
    )


def widget(result_id: UUID | str, *, metric: str = "revenue") -> dict[str, Any]:
    return {
        "id": "revenue-kpi",
        "type": "kpi",
        "title": "Revenue",
        "result_id": str(result_id),
        "metric": metric,
    }


def dashboard_payload(result_id: UUID | str) -> dict[str, Any]:
    return {
        "title": "Revenue overview",
        "spec": {"spec_version": 1, "widgets": [widget(result_id)]},
    }


def test_create_polls_and_persists_a_grounded_answer(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, session, _storage, provider = analysis_env
    provider.responses = [
        plan(step(1, "calculate_kpi", metric="revenue")),
        grounded_answer("865.50"),
    ]

    created = create_analysis(client)
    assert created.status_code == 202, created.text
    created_body = created.json()
    assert created_body["status"] == "queued"
    request_id = created.headers["X-Request-ID"]
    analysis_id = created_body["id"]

    session.expire_all()
    polled = get_analysis(client, analysis_id)
    assert polled.status_code == 200, polled.text
    body = polled.json()
    assert body["status"] == "succeeded"
    assert body["error_code"] is None
    assert body["error_message"] is None
    assert body["request_text"] == "What was total revenue?"
    assert body["plan"]["status"] == "planned"
    assert body["answer"]["status"] == "succeeded"
    observation = body["answer"]["observations"][0]
    assert observation["metric"] == "revenue"
    assert len(observation["result_ids"]) == 1

    step_names = [item["step_name"] for item in body["steps"]]
    assert step_names[0] == "run"
    assert "plan" in step_names
    assert "tool" in step_names
    assert step_names[-3:] == ["answer", "recommendations", "run"]
    assert any(item["result_ids"] == observation["result_ids"] for item in body["steps"])

    result_id = UUID(observation["result_ids"][0])
    stored_result = session.get(AnalysisResult, result_id)
    assert stored_result is not None
    assert stored_result.result_type == "metrics_query"

    session.expire_all()
    run = session.get(Run, UUID(analysis_id))
    assert run is not None
    assert run.status == "succeeded"
    assert run.summary_json is not None
    assert run.summary_json["envelope_version"] == 1
    assert run.summary_json["answer"]["status"] == "succeeded"
    assert run.summary_json["answer"]["recommendations"]["status"] == "unavailable"
    assert "payload_json" not in str(run.summary_json)
    assert run.summary_json["tools"][0]["tool"] == "calculate_kpi"
    assert run.summary_json["tools"][0]["result_ids"] == observation["result_ids"]
    assert run.plan_json is not None

    events = list(session.scalars(select(AgentEvent).where(AgentEvent.run_id == run.id)))
    assert events
    assert {event.request_id for event in events} == {request_id}


def test_needs_input_is_terminal_and_has_no_error(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, session, _storage, provider = analysis_env
    provider.responses = [needs_input_plan("Which column holds the order date?")]

    created = create_analysis(client, request_text="Show monthly revenue.")
    assert created.status_code == 202, created.text

    session.expire_all()
    body = get_analysis(client, created.json()["id"]).json()
    assert body["status"] == "needs_input"
    assert body["error_code"] is None
    assert body["error_message"] is None
    assert body["answer"]["status"] == "needs_input"
    assert body["answer"]["clarifying_question"] == "Which column holds the order date?"
    assert body["answer"]["missing_data"] == ["order date column"]
    assert body["answer"]["observations"] == []

    session.expire_all()
    run = session.get(Run, UUID(created.json()["id"]))
    assert run is not None
    assert run.status == "needs_input"
    assert run.finished_at is not None
    assert run.error_code is None


def test_provider_failure_returns_a_safe_message_without_internals(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, session, _storage, provider = analysis_env
    provider.failure = LLMTransportError(
        f"POST /private/storage/raw.csv failed with Bearer {SECRET_TEXT}"
    )

    created = create_analysis(client)
    assert created.status_code == 202, created.text

    session.expire_all()
    response = get_analysis(client, created.json()["id"])
    body = response.json()
    assert body["status"] == "failed"
    assert body["error_code"] == "AGENT_TOOL_FAILED"
    assert body["error_message"] == "The analysis service could not be reached."
    assert SECRET_TEXT not in response.text
    assert "/private/storage" not in response.text
    assert "Bearer" not in response.text

    session.expire_all()
    events = list(
        session.scalars(select(AgentEvent).where(AgentEvent.run_id == UUID(created.json()["id"])))
    )
    serialized = " ".join(str(event.event_json) for event in events)
    assert SECRET_TEXT not in serialized
    assert "/private/storage" not in serialized
    assert "raw.csv" not in serialized


def test_unexpected_failure_is_mapped_to_a_generic_error(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, session, _storage, provider = analysis_env
    provider.failure = RuntimeError(f"boom at /private/secret with {SECRET_TEXT}")

    created = create_analysis(client)
    assert created.status_code == 202, created.text

    session.expire_all()
    response = get_analysis(client, created.json()["id"])
    body = response.json()
    assert body["status"] == "failed"
    assert body["error_code"] == "AGENT_TOOL_FAILED"
    assert body["error_message"] == "The analysis could not be completed."
    assert SECRET_TEXT not in response.text
    assert "/private/secret" not in response.text
    assert "boom" not in response.text


def test_another_user_and_unknown_analyses_return_404(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, session, _storage, provider = analysis_env
    provider.responses = [needs_input_plan("Which period should I use?")]

    created = create_analysis(client)
    analysis_id = created.json()["id"]

    session.expire_all()
    foreign = get_analysis(client, analysis_id, user_id=USER_B)
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "AGENT_ANALYSIS_NOT_FOUND"

    missing = get_analysis(client, "99999999-9999-4999-8999-999999999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "AGENT_ANALYSIS_NOT_FOUND"

    foreign_create = create_analysis(client, dataset_id=DATASET_B, user_id=USER_A)
    assert foreign_create.status_code == 404
    assert foreign_create.json()["error"]["code"] == "DATASET_NOT_FOUND"


def test_create_rejects_a_dataset_that_is_not_ready(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, _session, _storage, _provider = analysis_env

    response = create_analysis(client, dataset_id=DATASET_NOT_READY)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DATASET_NOT_READY"

    foreign_version = create_analysis(
        client,
        version_id=UUID("e3333333-3333-4333-8333-333333333333"),
    )
    assert foreign_version.status_code == 404
    assert foreign_version.json()["error"]["code"] == "DATASET_VERSION_NOT_FOUND"


def test_dashboard_handoff_only_accepts_results_from_the_analysis(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, session, _storage, provider = analysis_env
    provider.responses = [
        plan(step(1, "calculate_kpi", metric="revenue")),
        grounded_answer("865.50"),
    ]

    created = create_analysis(client)
    analysis_id = created.json()["id"]

    session.expire_all()
    body = get_analysis(client, analysis_id).json()
    result_id = body["answer"]["observations"][0]["result_ids"][0]

    saved = client.post(
        f"/api/v1/analyses/{analysis_id}/dashboard",
        json=dashboard_payload(result_id),
        headers=auth_header(USER_A),
    )
    assert saved.status_code == 201, saved.text
    saved_body = saved.json()
    assert saved_body["title"] == "Revenue overview"
    assert saved_body["spec"]["widgets"][0]["result_id"] == result_id
    assert saved_body["widgets"][0]["available"] is True
    assert saved_body["widgets"][0]["metric"] == "revenue"

    foreign_result = client.post(
        f"/api/v1/analyses/{analysis_id}/dashboard",
        json=dashboard_payload("f1111111-1111-4111-8111-111111111111"),
        headers=auth_header(USER_A),
    )
    assert foreign_result.status_code == 400
    assert foreign_result.json()["error"]["code"] == "AGENT_TOOL_INVALID_INPUT"

    foreign_user = client.post(
        f"/api/v1/analyses/{analysis_id}/dashboard",
        json=dashboard_payload(result_id),
        headers=auth_header(USER_B),
    )
    assert foreign_user.status_code == 404
    assert foreign_user.json()["error"]["code"] == "AGENT_ANALYSIS_NOT_FOUND"


def test_dashboard_handoff_requires_a_completed_analysis(
    analysis_env: tuple[TestClient, Session, MemoryStorage, ScriptedProvider],
) -> None:
    client, session, _storage, provider = analysis_env
    provider.responses = [needs_input_plan("Which period should I use?")]

    created = create_analysis(client)
    analysis_id = created.json()["id"]

    session.expire_all()
    response = client.post(
        f"/api/v1/analyses/{analysis_id}/dashboard",
        json=dashboard_payload("f1111111-1111-4111-8111-111111111111"),
        headers=auth_header(USER_A),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "AGENT_ANALYSIS_NOT_READY"


def test_event_sanitizer_removes_paths_secrets_and_raw_rows() -> None:
    cleaned = sanitize_event_json(
        {
            "tool": "calculate_kpi",
            "summary": "Revenue was read from projects/a/raw.csv",
            "storage_path": "/private/raw/a.csv",
            "payload_json": {"rows": [["secret", 1]]},
            "api_key": SECRET_TEXT,
            "result_ids": ["f1111111-1111-4111-8111-111111111111"],
            "attempt": 2,
            "nested": {"note": f"Bearer {SECRET_TEXT}"},
            "long_list": list(range(100)),
        }
    )

    assert cleaned is not None
    assert cleaned["tool"] == "calculate_kpi"
    assert cleaned["attempt"] == 2
    assert cleaned["result_ids"] == ["f1111111-1111-4111-8111-111111111111"]
    assert "summary" not in cleaned
    assert "storage_path" not in cleaned
    assert "payload_json" not in cleaned
    assert "api_key" not in cleaned
    assert "nested" not in cleaned
    assert len(cleaned["long_list"]) == 20
    serialized = str(cleaned)
    assert SECRET_TEXT not in serialized
    assert "/private" not in serialized
    assert "raw.csv" not in serialized
