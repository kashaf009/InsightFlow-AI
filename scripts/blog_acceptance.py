#!/usr/bin/env python3
"""Run the blog acceptance flow against a live backend.

This is the executable form of ``docs/blog_plan.md`` section 9.4. It exercises the
real HTTP API, real research, real text generation, real image generation, the
PDF export, revision lineage, state restore, and session deletion.

Requirements:

* A running backend with ``BLOG_ENABLED=true`` and working Tavily/Euri keys.
* Start the backend **without** ``--reload``; a reload mid-run cancels the
  graph and looks like a network failure.
* A Supabase access token for a signed-in user and a project they own.

Environment:

``BLOG_ACCESS_TOKEN``
    Supabase access token. Required. Never printed.
``BLOG_PROJECT_ID``
    UUID of a project owned by the token's user. Required.
``BLOG_BASE_URL``
    Backend origin. Default: ``http://127.0.0.1:8000``.
``BLOG_ACCEPTANCE_TIMEOUT``
    Seconds to wait for each generation. Default: 900.
``BLOG_ACCEPTANCE_KEEP``
    Set to ``1`` to keep the generated session for inspection.

Usage::

    BLOG_ACCESS_TOKEN=... BLOG_PROJECT_ID=... \\
        python3 scripts/blog_acceptance.py --yes

The run costs two text generations and at least one image. Pass ``--yes`` to
skip the confirmation prompt. A failed run keeps its session and prints its ID
so you can inspect the activity trace in the browser.

Exit codes: 0 all checks passed, 1 a check failed, 2 configuration is missing.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_SECONDS = 900
READ_TIMEOUT_SECONDS = 60
TERMINAL_DOCUMENT_STATUSES = {"ready", "failed"}

ACCEPTANCE_MESSAGE = (
    "Write a 1,200-word article for RevOps leaders on why data quality is a revenue lever."
)
REVISION_INSTRUCTION = "Make the playbook section more practical and add a governance section."
REQUIRED_NODES = (
    "router",
    "research",
    "orchestrator",
    "write_section",
    "reduce",
    "merge",
    "quality",
    "seo",
    "image_generate",
    "image_place",
    "finalize",
)


class AcceptanceError(RuntimeError):
    """A failed check with a user-safe explanation."""


class ConfigurationError(RuntimeError):
    """Missing or invalid environment configuration."""


@dataclass(frozen=True)
class Config:
    base_url: str
    token: str
    project_id: str
    timeout_seconds: int
    keep_session: bool


class Client:
    """Minimal JSON/SSE client that keeps credentials out of log output."""

    def __init__(self, base_url: str, token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self._token = token

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        accept: str = "application/json",
        timeout: int = READ_TIMEOUT_SECONDS,
    ) -> urllib.request.Request:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, method=method)
        request.add_header("Authorization", f"Bearer {self._token}")
        request.add_header("Accept", accept)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        return request

    def open(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        accept: str = "application/json",
        timeout: int = READ_TIMEOUT_SECONDS,
    ) -> Any:
        request = self._request(method, path, body, accept=accept, timeout=timeout)
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            raise AcceptanceError(_describe_http_error(exc)) from None
        except urllib.error.URLError as exc:
            raise AcceptanceError(
                f"Cannot reach {self.base_url}: {exc.reason}. "
                "Is the backend running without --reload?"
            ) from None

    def json(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
    ) -> tuple[int, Any]:
        with self.open(method, path, body) as response:
            status = response.status
            payload = response.read()
        if status == 204 or not payload:
            return status, None
        try:
            return status, json.loads(payload)
        except json.JSONDecodeError:
            raise AcceptanceError(f"{method} {path} returned non-JSON content.") from None

    def bytes(self, path: str, *, timeout: int = 120) -> tuple[int, bytes]:
        with self.open("GET", path, timeout=timeout) as response:
            return response.status, response.read()

    def open_stream(self, path: str) -> Any:
        request = self._request("GET", path, accept="text/event-stream")
        try:
            return urllib.request.urlopen(request, timeout=READ_TIMEOUT_SECONDS)
        except urllib.error.HTTPError as exc:
            raise AcceptanceError(_describe_http_error(exc)) from None
        except urllib.error.URLError as exc:
            raise AcceptanceError(f"Stream connection failed: {exc.reason}") from None

    def status_of(self, url: str) -> int:
        """Return the status for a media URL without following redirects."""

        parsed = urllib.parse.urlsplit(url)
        target = url if parsed.scheme else self.base_url + url
        request = urllib.request.Request(target, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=READ_TIMEOUT_SECONDS) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            return exc.code
        except urllib.error.URLError as exc:
            raise AcceptanceError(f"Media link check failed: {exc.reason}") from None


def _describe_http_error(exc: urllib.error.HTTPError) -> str:
    """Format the documented error envelope without echoing secrets."""

    raw = exc.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return f"HTTP {exc.code}"
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return f"HTTP {exc.code}"
    code = error.get("code") or "HTTP_ERROR"
    message = error.get("message") or "The request failed."
    next_step = error.get("next_step")
    detail = f" ({next_step})" if next_step else ""
    return f"HTTP {exc.code} {code}: {message}{detail}"


def _iter_events(response: Any) -> Iterator[dict[str, Any]]:
    """Yield server-sent events as ``{"event": name, "data": payload}``."""

    event: str | None = None
    data_lines: list[str] = []
    for raw in response:
        line = raw.decode("utf-8").rstrip("\r\n")
        if not line:
            if data_lines:
                try:
                    payload = json.loads("\n".join(data_lines))
                except json.JSONDecodeError:
                    payload = {}
                yield {"event": event, "data": payload}
            event, data_lines = None, []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        if field == "event":
            event = value.strip()
        elif field == "data":
            data_lines.append(value.lstrip())
    if data_lines:
        try:
            payload = json.loads("\n".join(data_lines))
        except json.JSONDecodeError:
            payload = {}
        yield {"event": event, "data": payload}


def _load_config() -> Config:
    token = os.environ.get("BLOG_ACCESS_TOKEN", "").strip()
    project_id = os.environ.get("BLOG_PROJECT_ID", "").strip()
    if not token:
        raise ConfigurationError(
            "BLOG_ACCESS_TOKEN is required. Sign in, then copy the access token "
            "from the browser session or your Supabase client."
        )
    if not project_id:
        raise ConfigurationError("BLOG_PROJECT_ID is required (a project UUID you own).")

    base_url = os.environ.get("BLOG_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL
    if not base_url.startswith(("http://", "https://")):
        raise ConfigurationError("BLOG_BASE_URL must start with http:// or https://.")

    raw_timeout = os.environ.get("BLOG_ACCEPTANCE_TIMEOUT", "").strip()
    try:
        timeout = int(raw_timeout) if raw_timeout else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        raise ConfigurationError("BLOG_ACCEPTANCE_TIMEOUT must be an integer.") from None
    if timeout < 60:
        raise ConfigurationError("BLOG_ACCEPTANCE_TIMEOUT must be at least 60 seconds.")

    return Config(
        base_url=base_url,
        token=token,
        project_id=project_id,
        timeout_seconds=timeout,
        keep_session=os.environ.get("BLOG_ACCEPTANCE_KEEP", "").strip() == "1",
    )


def _step(number: int, total: int, label: str) -> None:
    print(f"[{number:>2}/{total}] {label:<34}", end=" ", flush=True)


def _pass(detail: str = "") -> None:
    print("PASS" + (f"  {detail}" if detail else ""), flush=True)


def _fail(detail: str) -> None:
    print("FAIL", flush=True)
    raise AcceptanceError(detail)


def _require(condition: bool, detail: str) -> None:
    if not condition:
        _fail(detail)


def _stream_run(
    client: Client,
    path: str,
    task_id: str,
    timeout_seconds: int,
) -> tuple[list[str], list[str], str | None]:
    """Consume one task's SSE stream and return its nodes, router modes, error."""

    nodes: list[str] = []
    modes: list[str] = []
    error_message: str | None = None
    deadline = time.monotonic() + timeout_seconds
    response = client.open_stream(path)
    try:
        with response:
            for event in _iter_events(response):
                if time.monotonic() > deadline:
                    raise AcceptanceError(
                        f"Generation did not finish within {timeout_seconds}s. "
                        "The session was kept for inspection."
                    )
                kind = event.get("event") or event["data"].get("type")
                data = event["data"]
                if kind == "thought":
                    if str(data.get("task_id")) != task_id:
                        continue
                    metadata = data.get("metadata") or {}
                    node = metadata.get("node")
                    if not node:
                        thought_type = str(data.get("thought_type") or "")
                        node = thought_type.removeprefix("blog.")
                    if node:
                        nodes.append(str(node))
                    mode = metadata.get("mode")
                    if node == "router" and mode:
                        modes.append(str(mode))
                elif kind == "error":
                    error = data.get("error") or {}
                    error_message = str(error.get("message") or data.get("message") or "failed")
                elif kind == "done" and str(data.get("task_id")) == task_id:
                    return nodes, modes, error_message
    except TimeoutError:
        raise AcceptanceError(
            "The event stream went idle for too long. The backend may have restarted mid-run."
        ) from None

    raise AcceptanceError("The event stream ended before the task reported completion.")


def _wait_for_document(
    client: Client,
    project_id: str,
    session_id: str,
    document_id: str,
    timeout_seconds: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Poll state until the document reaches a terminal status."""

    path = f"/api/v1/projects/{project_id}/blog/sessions/{session_id}/state"
    deadline = time.monotonic() + min(timeout_seconds, 120)
    last_state: dict[str, Any] = {}
    while time.monotonic() < deadline:
        _, state = client.json("GET", path)
        last_state = state or {}
        for document in last_state.get("documents", []):
            if str(document.get("id")) == document_id:
                if document.get("status") in TERMINAL_DOCUMENT_STATUSES:
                    return last_state, document
        time.sleep(2)
    raise AcceptanceError(
        f"Document {document_id} did not finish. Last state: {last_state.get('is_generating')!r}."
    )


def _preview(client: Client, project_id: str, document_id: str) -> dict[str, Any]:
    _, preview = client.json(
        "GET", f"/api/v1/projects/{project_id}/blog/documents/{document_id}/preview"
    )
    return preview


def _pdf(client: Client, project_id: str, document_id: str) -> bytes:
    _, content = client.bytes(f"/api/v1/projects/{project_id}/blog/documents/{document_id}/pdf")
    return content


def run_acceptance(config: Config) -> None:
    total = 12
    client = Client(config.base_url, config.token)
    project = config.project_id
    session_id: str | None = None
    media_url: str | None = None

    print("Blog acceptance run")
    print(f"  base:    {config.base_url}")
    print(f"  project: {project}")
    print()

    try:
        _step(1, total, "create session")
        _, session = client.json(
            "POST",
            f"/api/v1/projects/{project}/blog/sessions",
            {"title": "Blog acceptance run"},
        )
        session_id = str(session["id"])
        _pass(session_id)

        _step(2, total, "start research-backed article")
        _, accepted = client.json(
            "POST",
            f"/api/v1/projects/{project}/blog/sessions/{session_id}/messages",
            {
                "message": ACCEPTANCE_MESSAGE,
                "brief": {
                    "audience": "RevOps leaders",
                    "tone": "analytical",
                    "target_word_count": 1200,
                    "research_mode": "always",
                    "image_mode": "always",
                },
                "client_request_id": f"acceptance-{session_id}",
            },
        )
        _require(bool(accepted.get("task_id")), "the API did not return a task")
        _require(bool(accepted.get("document_id")), "the API did not return a document")
        task_id = str(accepted["task_id"])
        document_id = str(accepted["document_id"])
        _require(accepted["status"] == "processing", f"unexpected status {accepted['status']}")
        _pass(f"task {task_id}")

        _step(3, total, "stream activity and routing")
        nodes, modes, error_message = _stream_run(
            client,
            f"/api/v1/projects/{project}/blog/sessions/{session_id}/stream",
            task_id,
            config.timeout_seconds,
        )
        _require(error_message is None, f"generation failed: {error_message}")
        _require("research" in modes, f"router did not choose research (modes: {modes or 'none'})")
        missing = [node for node in REQUIRED_NODES if node not in nodes]
        _require(not missing, f"missing graph nodes: {', '.join(missing)}")
        _pass(f"{len(nodes)} thoughts, research mode")

        _step(4, total, "document completes")
        _, document = _wait_for_document(
            client, project, session_id, document_id, config.timeout_seconds
        )
        _require(document["status"] == "ready", f"document status is {document['status']}")
        _require((document.get("word_count") or 0) >= 800, "article is shorter than 800 words")
        _pass(f"v{document['version']}, {document['word_count']} words")

        _step(5, total, "sources and images")
        preview = _preview(client, project, document_id)
        sources = preview.get("sources") or []
        images = [
            image
            for image in preview.get("images") or []
            if image.get("status") == "ready" and image.get("url")
        ]
        _require(len(sources) >= 3, f"expected at least 3 sources, found {len(sources)}")
        _require(len(images) >= 1, "expected at least 1 ready image")
        media_url = images[0]["url"]
        _pass(f"{len(sources)} sources, {len(images)} images")

        _step(6, total, "preview structure")
        markdown = preview.get("markdown") or ""
        _require(markdown.lstrip().startswith("# "), "preview does not start with a title heading")
        _require("\n## " in markdown, "preview has no section headings")
        _require(bool(preview.get("word_count")), "preview reports no word count")
        _require(bool(preview.get("etag")), "preview has no ETag")
        _pass(f"{preview['word_count']} words")

        _step(7, total, "PDF export")
        first_pdf = _pdf(client, project, document_id)
        _require(first_pdf.startswith(b"%PDF"), "PDF response is not a PDF")
        _require(len(first_pdf) > 5000, "PDF is unexpectedly small")
        _pass(f"{len(first_pdf) // 1024} KiB")

        _step(8, total, "revise into a new version")
        _, revision = client.json(
            "POST",
            f"/api/v1/projects/{project}/blog/documents/{document_id}/revise",
            {"instruction": REVISION_INSTRUCTION},
        )
        _require(
            revision["status"] == "revision_started",
            f"unexpected revision status {revision['status']}",
        )
        _require(bool(revision.get("document_id")), "revision did not create a document")
        _require(bool(revision.get("task_id")), "revision did not create a task")
        revision_id = str(revision["document_id"])
        _require(revision_id != document_id, "revision reused the original document")
        revision_nodes, _, revision_error = _stream_run(
            client,
            f"/api/v1/projects/{project}/blog/sessions/{session_id}/stream",
            str(revision["task_id"]),
            config.timeout_seconds,
        )
        _require(revision_error is None, f"revision failed: {revision_error}")
        _require("write_section" in revision_nodes, "revision did not write any sections")
        _, revision_document = _wait_for_document(
            client, project, session_id, revision_id, config.timeout_seconds
        )
        _require(revision_document["status"] == "ready", "revision is not ready")
        _require(
            revision_document["supersedes_id"] == document_id,
            "revision does not point at the original version",
        )
        _pass(f"v{revision_document['version']} supersedes v{document['version']}")

        _step(9, total, "original version remains readable")
        _, original = client.json("GET", f"/api/v1/projects/{project}/blog/documents/{document_id}")
        _require(bool(original.get("content_markdown")), "original version has no content")
        _require(original["summary"]["status"] == "ready", "original version is no longer ready")
        _pass(f"{len(original['content_markdown'])} characters")

        _step(10, total, "revised preview and PDF")
        revised = _preview(client, project, revision_id)
        _require(
            revised.get("markdown") != preview.get("markdown"),
            "revision did not change the article",
        )
        revised_pdf = _pdf(client, project, revision_id)
        _require(revised_pdf.startswith(b"%PDF"), "revised PDF response is not a PDF")
        if "governance" not in (revised.get("markdown") or "").lower():
            print("     note: the model did not include the word 'governance'; review manually.")
        _pass(f"{revised['word_count']} words")

        _step(11, total, "state restores after reload")
        _, restored = client.json(
            "GET", f"/api/v1/projects/{project}/blog/sessions/{session_id}/state"
        )
        _require(len(restored.get("documents") or []) == 2, "expected exactly two versions")
        _require(
            str(restored.get("active_document_id")) == revision_id,
            "state does not restore the latest version",
        )
        _require(bool(restored.get("thoughts")), "state did not restore the activity trace")
        _require(not restored.get("is_generating"), "state still reports generation")
        _pass(f"{len(restored['thoughts'])} thoughts")

        if config.keep_session:
            print()
            print(f"Kept session {session_id} for inspection.")
            return

        _step(12, total, "delete session and media")
        _, sessions = client.json("GET", f"/api/v1/projects/{project}/blog/sessions")
        _require(
            any(str(item["id"]) == session_id for item in sessions),
            "session is missing from the list before deletion",
        )
        status, _ = client.json("DELETE", f"/api/v1/projects/{project}/blog/sessions/{session_id}")
        _require(status == 204, f"unexpected delete status {status}")
        _, sessions = client.json("GET", f"/api/v1/projects/{project}/blog/sessions")
        _require(
            all(str(item["id"]) != session_id for item in sessions),
            "deleted session is still listed",
        )
        try:
            client.json("GET", f"/api/v1/projects/{project}/blog/sessions/{session_id}/state")
        except AcceptanceError as exc:
            _require("HTTP 404" in str(exc), f"state did not return 404 after deletion: {exc}")
        else:
            _fail("state still resolves after deletion")
        try:
            client.json("GET", f"/api/v1/projects/{project}/blog/documents/{revision_id}/preview")
        except AcceptanceError as exc:
            _require("HTTP 404" in str(exc), f"preview did not return 404 after deletion: {exc}")
        else:
            _fail("preview still resolves after deletion")
        if media_url:
            media_status = client.status_of(media_url)
            _require(
                media_status in {403, 404},
                f"deleted image link still resolves with HTTP {media_status}",
            )
        _pass("rows and capability links removed")

    except AcceptanceError:
        if session_id:
            print()
            print(f"Session kept for inspection: {session_id}")
        raise

    print()
    print("All acceptance checks passed.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the blog acceptance flow against a live backend.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="skip the confirmation prompt (the run calls paid providers)",
    )
    args = parser.parse_args()

    try:
        config = _load_config()
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    if not args.yes:
        if not sys.stdin.isatty():
            print(
                "Refusing to start without confirmation. Pass --yes in non-interactive runs.",
                file=sys.stderr,
            )
            return 2
        answer = (
            input(
                "This run generates one article plus one revision using live "
                "providers. Continue? [y/N] "
            )
            .strip()
            .lower()
        )
        if answer not in {"y", "yes"}:
            print("Cancelled.")
            return 2

    try:
        run_acceptance(config)
    except AcceptanceError as exc:
        print(f"\nAcceptance failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
