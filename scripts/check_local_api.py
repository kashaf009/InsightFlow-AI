#!/usr/bin/env python3
"""Check that the local API is reachable and allows the frontend origin.

This is a network diagnostic for developers: it reads no credentials and prints
no tokens. It calls only the public health endpoint and a CORS preflight, so it
is safe to run before starting the browser.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlparse
from dataclasses import dataclass
from typing import Any

DEFAULT_API_BASE_URL = "http://localhost:8000/api/v1"
DEFAULT_FRONTEND_ORIGIN = "http://localhost:3000"

Opener = Callable[[urllib.request.Request], Any]


@dataclass(frozen=True)
class CheckResult:
    """One diagnostic outcome, safe to print verbatim."""

    name: str
    ok: bool
    detail: str


def _request(opener: Opener, request: urllib.request.Request) -> tuple[int, dict[str, str], str]:
    """Return status, lowercase headers, and text body from one request."""

    try:
        response = opener(request)
    except urllib.error.HTTPError as error:
        response = error
    try:
        status = int(getattr(response, "status", None) or response.getcode())
        headers = {key.lower(): value for key, value in response.headers.items()}
        body = response.read().decode("utf-8", "replace")
    finally:
        close = getattr(response, "close", None)
        if close is not None:
            close()
    return status, headers, body


def check_health(api_base_url: str, opener: Opener) -> CheckResult:
    """Verify the public health contract at ``<base>/health``."""

    url = f"{api_base_url.rstrip('/')}/health"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        status, _headers, body = _request(opener, request)
    except Exception as error:
        return CheckResult("health", False, f"{url} is unreachable: {error}")

    if status != 200:
        return CheckResult("health", False, f"{url} returned HTTP {status}")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return CheckResult("health", False, f"{url} did not return JSON")
    if payload.get("status") != "ok":
        return CheckResult("health", False, f"{url} did not report status=ok")
    version = payload.get("version", "unknown")
    return CheckResult("health", True, f"{url} returned status=ok, version={version}")


def check_cors(api_base_url: str, origin: str, opener: Opener) -> CheckResult:
    """Verify a browser preflight from the exact frontend origin."""

    url = f"{api_base_url.rstrip('/')}/workspace"
    request = urllib.request.Request(
        url,
        method="OPTIONS",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    try:
        status, headers, _body = _request(opener, request)
    except Exception as error:
        return CheckResult("cors", False, f"{url} preflight is unreachable: {error}")

    if status not in {200, 204}:
        return CheckResult("cors", False, f"{url} preflight returned HTTP {status}")
    allowed_origin = headers.get("access-control-allow-origin")
    if allowed_origin != origin:
        return CheckResult(
            "cors",
            False,
            f"{url} allows {allowed_origin or 'no origin'}, expected {origin}",
        )
    methods = headers.get("access-control-allow-methods", "").upper()
    if "POST" not in methods:
        return CheckResult("cors", False, f"{url} preflight does not allow POST")
    allowed_headers = headers.get("access-control-allow-headers", "").lower()
    missing = [name for name in ("authorization", "content-type") if name not in allowed_headers]
    if missing:
        return CheckResult("cors", False, f"{url} preflight does not allow {', '.join(missing)}")
    return CheckResult("cors", True, f"{url} allows POST from {origin}")


def check_browser_origin(api_base_url: str, origin: str) -> CheckResult:
    """Flag HTTPS pages pointed at a plain HTTP API (mixed content is blocked)."""

    api = urlparse(api_base_url)
    page = urlparse(origin)
    if page.scheme == "https" and api.scheme == "http":
        return CheckResult(
            "browser-origin",
            False,
            f"{origin} is HTTPS but {api_base_url} is HTTP; browsers block mixed content. "
            "Use an HTTPS API URL or a same-origin proxy.",
        )
    if page.scheme == "https" and api.scheme == "":
        return CheckResult(
            "browser-origin",
            True,
            f"{origin} uses a same-origin API path; no mixed content.",
        )
    return CheckResult(
        "browser-origin",
        True,
        f"{origin} can call {api_base_url} without mixed-content blocking.",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api-base-url",
        default=os.getenv("NEXT_PUBLIC_API_BASE_URL", DEFAULT_API_BASE_URL),
        help="API base URL from frontend/.env.local",
    )
    parser.add_argument(
        "--origin",
        default=os.getenv("FRONTEND_ORIGIN", DEFAULT_FRONTEND_ORIGIN),
        help="Exact browser origin allowed by CORS",
    )
    args = parser.parse_args(argv)

    results = [
        check_browser_origin(args.api_base_url, args.origin),
        check_health(args.api_base_url, urllib.request.urlopen),
        check_cors(args.api_base_url, args.origin, urllib.request.urlopen),
    ]
    for result in results:
        prefix = "PASS" if result.ok else "FAIL"
        print(f"{prefix} {result.name}: {result.detail}")
    if all(result.ok for result in results):
        print("Local API is ready for browser QA.")
        return 0
    print("Fix the failures above before opening the frontend.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
