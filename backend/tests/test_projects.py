from collections.abc import Iterator
from time import time
from uuid import UUID

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db_session
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

TEST_SECRET = "project-test-secret-that-is-long-enough"
USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")


@pytest.fixture
def project_client() -> Iterator[TestClient]:
    engine: Engine = create_engine(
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
    with TestClient(application) as client:
        yield client
    session.close()
    engine.dispose()


def auth_header(user_id: UUID) -> dict[str, str]:
    token = jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "exp": int(time()) + 300,
        },
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def test_owner_can_create_list_view_and_delete_project(project_client: TestClient) -> None:
    create_response = project_client.post(
        "/api/v1/projects",
        headers=auth_header(USER_A),
        json={"name": "  Sales workspace  "},
    )

    assert create_response.status_code == 201
    project = create_response.json()
    assert project["name"] == "Sales workspace"
    project_id = project["id"]

    list_response = project_client.get("/api/v1/projects", headers=auth_header(USER_A))
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [project_id]

    get_response = project_client.get(
        f"/api/v1/projects/{project_id}",
        headers=auth_header(USER_A),
    )
    assert get_response.status_code == 200
    assert get_response.json()["id"] == project_id

    delete_response = project_client.delete(
        f"/api/v1/projects/{project_id}",
        headers=auth_header(USER_A),
    )
    assert delete_response.status_code == 204

    assert (
        project_client.get(
            f"/api/v1/projects/{project_id}",
            headers=auth_header(USER_A),
        ).status_code
        == 404
    )


def test_second_user_cannot_read_or_delete_another_users_project(
    project_client: TestClient,
) -> None:
    create_response = project_client.post(
        "/api/v1/projects",
        headers=auth_header(USER_A),
        json={"name": "Private workspace"},
    )
    project_id = create_response.json()["id"]

    list_response = project_client.get("/api/v1/projects", headers=auth_header(USER_B))
    assert list_response.status_code == 200
    assert list_response.json() == []

    get_response = project_client.get(
        f"/api/v1/projects/{project_id}",
        headers=auth_header(USER_B),
    )
    assert get_response.status_code == 404
    assert get_response.json()["error"]["code"] == "PROJECT_NOT_FOUND"

    delete_response = project_client.delete(
        f"/api/v1/projects/{project_id}",
        headers=auth_header(USER_B),
    )
    assert delete_response.status_code == 404

    assert (
        project_client.get(
            f"/api/v1/projects/{project_id}",
            headers=auth_header(USER_A),
        ).status_code
        == 200
    )


def test_project_name_validation_uses_error_envelope(project_client: TestClient) -> None:
    response = project_client.post(
        "/api/v1/projects",
        headers=auth_header(USER_A),
        json={"name": "   "},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
