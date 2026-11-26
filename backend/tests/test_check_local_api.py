"""Tests for the local API/CORS diagnostic (all requests are faked)."""

from __future__ import annotations

import importlib.util
import sys
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_local_api.py"
SPEC = importlib.util.spec_from_file_location("check_local_api", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
check_local_api = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = check_local_api
SPEC.loader.exec_module(check_local_api)


class FakeResponse:
    def __init__(self, status: int, headers: dict[str, str], body: str = "") -> None:
        self.status = status
        self.headers = headers
        self._body = body.encode()
        self.closed = False

    def getcode(self) -> int:
        return self.status

    def read(self) -> bytes:
        return self._body

    def close(self) -> None:
        self.closed = True


def make_opener(
    response: FakeResponse | Exception,
) -> tuple[Any, list[urllib.request.Request]]:
    seen: list[urllib.request.Request] = []

    def opener(request: urllib.request.Request) -> FakeResponse:
        seen.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    return opener, seen


def test_health_check_reads_the_public_contract() -> None:
    response = FakeResponse(200, {}, '{"status":"ok","version":"0.1.0"}')
    opener, seen = make_opener(response)

    result = check_local_api.check_health("http://localhost:8000/api/v1/", opener)

    assert result.ok
    assert "version=0.1.0" in result.detail
    assert seen[0].full_url == "http://localhost:8000/api/v1/health"
    assert response.closed


def test_health_check_reports_a_non_ok_response() -> None:
    opener, _seen = make_opener(FakeResponse(503, {}))

    result = check_local_api.check_health("http://localhost:8000/api/v1", opener)

    assert not result.ok
    assert "HTTP 503" in result.detail


def test_cors_check_accepts_the_exact_frontend_origin() -> None:
    response = FakeResponse(
        200,
        {
            "access-control-allow-origin": "http://localhost:3000",
            "access-control-allow-methods": "GET, POST",
            "access-control-allow-headers": "Accept, Authorization, Content-Type",
        },
    )
    opener, seen = make_opener(response)

    result = check_local_api.check_cors(
        "http://localhost:8000/api/v1", "http://localhost:3000", opener
    )

    assert result.ok
    assert seen[0].get_header("Origin") == "http://localhost:3000"
    assert seen[0].get_header("Access-control-request-method") == "POST"
    assert response.closed


def test_cors_check_rejects_a_different_allowed_origin() -> None:
    response = FakeResponse(
        200,
        {
            "access-control-allow-origin": "http://example.com",
            "access-control-allow-methods": "GET, POST",
            "access-control-allow-headers": "Authorization, Content-Type",
        },
    )
    opener, _seen = make_opener(response)

    result = check_local_api.check_cors(
        "http://localhost:8000/api/v1", "http://localhost:3000", opener
    )

    assert not result.ok
    assert "http://example.com" in result.detail
    assert "http://localhost:3000" in result.detail


def test_browser_origin_flags_mixed_content() -> None:
    result = check_local_api.check_browser_origin(
        "http://localhost:8000/api/v1", "https://app.example"
    )

    assert not result.ok
    assert "mixed content" in result.detail
    assert "HTTPS API URL or a same-origin proxy" in result.detail


def test_browser_origin_allows_https_and_same_origin_api() -> None:
    https_api = check_local_api.check_browser_origin(
        "https://api.example/api/v1", "https://app.example"
    )
    relative_api = check_local_api.check_browser_origin(
        "/api/v1", "https://app.example"
    )

    assert https_api.ok
    assert relative_api.ok
    assert "without mixed-content blocking" in https_api.detail
    assert "same-origin API path" in relative_api.detail
