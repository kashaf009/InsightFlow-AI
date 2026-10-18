from collections.abc import Iterator
from time import time
from typing import Annotated

import jwt
import pytest
from app.config.settings import Settings, get_settings
from app.core.auth import CurrentUser, get_current_user
from app.main import create_app
from fastapi import Depends, FastAPI, Query
from fastapi.testclient import TestClient

TEST_SECRET = "phase-1-test-secret-that-is-long-enough"


@pytest.fixture
def auth_client() -> Iterator[TestClient]:
    application: FastAPI = create_app()
    application.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        supabase_jwt_secret=TEST_SECRET,
        supabase_jwt_audience="authenticated",
    )

    @application.get("/protected")
    def protected(current_user: CurrentUser = Depends(get_current_user)) -> dict[str, str]:
        return {"user_id": current_user.user_id}

    @application.get("/validated")
    def validated(value: Annotated[int, Query(ge=1)]) -> dict[str, int]:
        return {"value": value}

    with TestClient(application) as client:
        yield client


def make_token(**overrides: object) -> str:
    payload: dict[str, object] = {
        "sub": "user-123",
        "aud": "authenticated",
        "exp": int(time()) + 300,
    }
    payload.update(overrides)
    return jwt.encode(payload, TEST_SECRET, algorithm="HS256")


def assert_error(response: object, status_code: int, code: str) -> None:
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "next_step", "request_id"}
    assert body["error"]["code"] == code
    assert body["error"]["request_id"] == response.headers["x-request-id"]


def test_missing_token_returns_stable_error(auth_client: TestClient) -> None:
    response = auth_client.get("/protected")

    assert_error(response, 401, "AUTH_REQUIRED")


def test_malformed_token_returns_stable_error(auth_client: TestClient) -> None:
    response = auth_client.get("/protected", headers={"Authorization": "Bearer not-a-jwt"})

    assert_error(response, 401, "INVALID_TOKEN")


def test_expired_token_is_rejected(auth_client: TestClient) -> None:
    response = auth_client.get(
        "/protected",
        headers={"Authorization": f"Bearer {make_token(exp=int(time()) - 60)}"},
    )

    assert_error(response, 401, "TOKEN_EXPIRED")


def test_wrong_audience_is_rejected(auth_client: TestClient) -> None:
    response = auth_client.get(
        "/protected",
        headers={"Authorization": f"Bearer {make_token(aud='another-app')}"},
    )

    assert_error(response, 401, "INVALID_TOKEN")


def test_valid_token_exposes_only_user_id(auth_client: TestClient) -> None:
    response = auth_client.get(
        "/protected",
        headers={"Authorization": f"Bearer {make_token(role='authenticated')}"},
    )

    assert response.status_code == 200
    assert response.json() == {"user_id": "user-123"}
    assert response.headers["x-request-id"].startswith("req_")


def test_safe_caller_request_id_is_preserved(auth_client: TestClient) -> None:
    response = auth_client.get(
        "/protected",
        headers={"X-Request-ID": "req_test_123"},
    )

    assert_error(response, 401, "AUTH_REQUIRED")
    assert response.headers["x-request-id"] == "req_test_123"


def test_validation_errors_use_the_same_envelope(auth_client: TestClient) -> None:
    response = auth_client.get("/validated", params={"value": "not-an-integer"})

    assert_error(response, 422, "VALIDATION_ERROR")
