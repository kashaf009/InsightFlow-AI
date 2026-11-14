import re
from asyncio import run

from app.config.settings import Settings
from app.core.errors import handle_unexpected_error
from app.main import app
from fastapi.testclient import TestClient
from starlette.requests import Request

client = TestClient(app)


def _request_with_origin(origin: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"origin", origin.encode())],
            "state": {},
        }
    )


def test_frontend_origin_can_preflight_project_post() -> None:
    response = client.options(
        "/api/v1/projects",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "POST" in response.headers["access-control-allow-methods"]


def test_second_local_frontend_port_can_preflight_project_post() -> None:
    response = client.options(
        "/api/v1/projects",
        headers={
            "Origin": "http://localhost:3001",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3001"


def test_unlisted_origin_is_not_allowed() -> None:
    response = client.options(
        "/api/v1/projects",
        headers={
            "Origin": "https://not-allowed.example",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_private_network_origin_can_preflight_in_development() -> None:
    for origin in ("http://10.69.162.151:3000", "http://192.168.1.40:4173"):
        response = client.options(
            "/api/v1/projects",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin


def test_development_regex_covers_loopback_and_private_ranges() -> None:
    regex = Settings(app_env="development").allowed_cors_origin_regex

    assert regex is not None
    for origin in (
        "http://localhost:4173",
        "http://127.0.0.1:8080",
        "http://[::1]:3000",
        "http://10.0.0.2:3000",
        "http://192.168.0.10:3000",
        "http://172.16.0.5:3000",
    ):
        assert re.fullmatch(regex, origin), origin
    for origin in ("https://not-allowed.example", "http://172.32.0.5:3000"):
        assert re.fullmatch(regex, origin) is None, origin


def test_production_keeps_exact_origins_only() -> None:
    settings = Settings(
        app_env="production",
        cors_allowed_origins="https://app.example.com, https://admin.example.com",
    )

    assert settings.allowed_cors_origins == [
        "https://app.example.com",
        "https://admin.example.com",
    ]
    assert settings.allowed_cors_origin_regex is None


def test_unexpected_error_keeps_cors_headers_for_allowed_origin() -> None:
    response = run(
        handle_unexpected_error(_request_with_origin("http://localhost:3000"), RuntimeError("boom"))
    )

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["vary"] == "Origin"


def test_unexpected_error_omits_cors_headers_for_unlisted_origin() -> None:
    response = run(
        handle_unexpected_error(
            _request_with_origin("https://not-allowed.example"), RuntimeError("boom")
        )
    )

    assert response.status_code == 500
    assert "access-control-allow-origin" not in response.headers
