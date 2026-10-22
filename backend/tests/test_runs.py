from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from time import time
from uuid import UUID

import jwt
import pytest
from app.api.endpoints.runs import router as runs_router
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.models import Dataset, DatasetVersion, Project, Run, RunStatus
from app.db.repositories.runs import RunRepository
from app.db.session import get_db_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "run-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


@pytest.fixture
def run_fixture() -> Iterator[tuple[TestClient, Session, object]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    application = create_app()
    application.include_router(runs_router)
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
            ),
            DatasetVersion(
                id=VERSION_ID,
                dataset_id=DATASET_ID,
                version=1,
                kind="raw",
                storage_path="projects/sales/raw/v1/sales.csv",
            ),
        ]
    )
    session.commit()
    with TestClient(application) as client:
        yield client, session, engine
    session.close()
    engine.dispose()


def auth_header(user_id: UUID) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "aud": "authenticated", "exp": int(time()) + 300},
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def create_run(session: Session) -> Run:
    run = RunRepository.create_queued(
        session,
        PROJECT_ID,
        USER_A,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
    )
    assert run is not None
    return run


def test_run_transitions_record_timestamps_and_safe_metadata(
    run_fixture: tuple[TestClient, Session, object],
) -> None:
    _client, session, _engine = run_fixture
    run = create_run(session)
    queued_at = run.created_at
    assert run.status == RunStatus.QUEUED.value

    started_at = datetime(2026, 1, 1, 12, tzinfo=UTC)
    running = RunRepository.mark_running(session, run.id, USER_A, at=started_at)
    assert running is not None
    assert running.status == RunStatus.RUNNING.value
    assert running.started_at == started_at.replace(tzinfo=None)
    assert running.finished_at is None

    finished_at = started_at + timedelta(seconds=5)
    succeeded = RunRepository.mark_succeeded(
        session,
        run.id,
        USER_A,
        summary={
            "row_count": 12,
            "column_count": 3,
            "format": "parquet",
            "storage_path": "projects/private/derived/data.parquet",
            "raw_records": [{"secret": "do not return"}],
        },
        at=finished_at,
    )
    assert succeeded is not None
    assert succeeded.status == RunStatus.SUCCEEDED.value
    assert succeeded.started_at == started_at.replace(tzinfo=None)
    assert succeeded.finished_at == finished_at.replace(tzinfo=None)
    assert succeeded.created_at == queued_at
    assert succeeded.summary_json == {
        "row_count": 12,
        "column_count": 3,
        "format": "parquet",
    }
    assert succeeded.error_code is None

    with pytest.raises(ValueError, match="Cannot transition"):
        RunRepository.mark_running(session, run.id, USER_A)


def test_failed_and_interrupted_transitions_store_only_safe_error_codes(
    run_fixture: tuple[TestClient, Session, object],
) -> None:
    _client, session, _engine = run_fixture
    failed_run = create_run(session)
    RunRepository.mark_running(session, failed_run.id, USER_A)
    failed = RunRepository.mark_failed(
        session,
        failed_run.id,
        USER_A,
        "MATERIALIZATION_FAILED",
        summary={"row_count": 4},
    )
    assert failed is not None
    assert failed.status == RunStatus.FAILED.value
    assert failed.error_code == "MATERIALIZATION_FAILED"
    assert failed.finished_at is not None

    interrupted_run = create_run(session)
    RunRepository.mark_running(session, interrupted_run.id, USER_A)
    interrupted = RunRepository.mark_interrupted(session, interrupted_run.id, USER_A)
    assert interrupted is not None
    assert interrupted.status == RunStatus.INTERRUPTED.value
    assert interrupted.error_code == "RUN_INTERRUPTED"
    assert interrupted.finished_at is not None


def test_run_repository_and_endpoint_isolate_project_owners(
    run_fixture: tuple[TestClient, Session, object],
) -> None:
    client, session, _engine = run_fixture
    assert (
        RunRepository.create_queued(
            session,
            PROJECT_ID,
            USER_B,
            dataset_id=DATASET_ID,
            dataset_version_id=VERSION_ID,
        )
        is None
    )
    run = create_run(session)

    assert RunRepository.get_for_owner(session, run.id, USER_B) is None
    assert RunRepository.mark_running(session, run.id, USER_B) is None

    owner_response = client.get(f"/api/v1/runs/{run.id}", headers=auth_header(USER_A))
    assert owner_response.status_code == 200
    assert owner_response.json()["id"] == str(run.id)

    other_response = client.get(f"/api/v1/runs/{run.id}", headers=auth_header(USER_B))
    assert other_response.status_code == 404
    assert other_response.json()["error"]["code"] == "RUN_NOT_FOUND"

    unauthenticated_response = client.get(f"/api/v1/runs/{run.id}")
    assert unauthenticated_response.status_code == 401


def test_run_response_excludes_internal_plans_and_storage_or_raw_content(
    run_fixture: tuple[TestClient, Session, object],
) -> None:
    client, session, _engine = run_fixture
    run = create_run(session)
    run.request_text = "customer's private request"
    run.plan_json = {"trace": "internal plan"}
    run.error_code = "parser trace: secret details"
    session.commit()

    response = client.get(f"/api/v1/runs/{run.id}", headers=auth_header(USER_A))

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["dataset_id"] == str(DATASET_ID)
    assert payload["dataset_version_id"] == str(VERSION_ID)
    assert "request_text" not in payload
    assert "plan_json" not in payload
    assert "storage_path" not in response.text
    assert "private request" not in response.text
    assert "internal plan" not in response.text
    assert payload["error_code"] == "RUN_FAILED"


def test_stale_recovery_interrupts_old_ingestion_and_profiling_runs(
    run_fixture: tuple[TestClient, Session, object],
) -> None:
    _client, session, _engine = run_fixture
    now = datetime(2026, 1, 2, 12, tzinfo=UTC)
    old_started_at = now - timedelta(hours=2)
    stale_run = create_run(session)
    stale_run.status = RunStatus.RUNNING.value
    stale_run.started_at = old_started_at
    active_run = create_run(session)
    active_run.status = RunStatus.RUNNING.value
    active_run.started_at = now - timedelta(minutes=5)
    stale_profile_run = RunRepository.create_queued(
        session,
        PROJECT_ID,
        USER_A,
        run_type="profiling",
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
    )
    assert stale_profile_run is not None
    stale_profile_run.status = RunStatus.RUNNING.value
    stale_profile_run.started_at = old_started_at
    active_profile_run = RunRepository.create_queued(
        session,
        PROJECT_ID,
        USER_A,
        run_type="profiling",
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
    )
    assert active_profile_run is not None
    active_profile_run.status = RunStatus.RUNNING.value
    active_profile_run.started_at = now - timedelta(minutes=5)
    other_run = Run(
        project_id=PROJECT_ID,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
        run_type="analysis",
        status=RunStatus.RUNNING.value,
        started_at=old_started_at,
    )
    session.add(other_run)
    session.commit()

    recovered = RunRepository.recover_stale(session, stale_before=now - timedelta(hours=1), now=now)

    assert recovered == 2
    assert stale_run.status == RunStatus.INTERRUPTED.value
    assert stale_run.finished_at == now.replace(tzinfo=None)
    assert stale_run.error_code == "STALE_RUN_INTERRUPTED"
    assert stale_run.summary_json == {"kind": "startup_recovery"}
    assert active_run.status == RunStatus.RUNNING.value
    assert stale_profile_run.status == RunStatus.INTERRUPTED.value
    assert stale_profile_run.finished_at == now.replace(tzinfo=None)
    assert stale_profile_run.error_code == "STALE_RUN_INTERRUPTED"
    assert stale_profile_run.summary_json == {"kind": "startup_recovery"}
    assert active_profile_run.status == RunStatus.RUNNING.value
    assert other_run.status == RunStatus.RUNNING.value
