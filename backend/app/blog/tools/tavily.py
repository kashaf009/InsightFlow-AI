"""Bounded Tavily research client for the blog agent.

Tavily is the only source of live web results. The wrapper normalizes its
response, caches each query, and never fetches an arbitrary URL directly.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from typing import Any, Literal
from urllib.parse import urlparse

from tavily import TavilyClient
from tavily.errors import (
    BadRequestError,
    ForbiddenError,
    InvalidAPIKeyError,
    MissingAPIKeyError,
    TavilyKeylessLimitError,
    UsageLimitExceededError,
)

from ...config.settings import Settings
from ..cache import BlogCache, get_blog_cache

logger = logging.getLogger(__name__)

DEFAULT_MAX_WORKERS = 4
_PERMANENT_ERRORS = (
    BadRequestError,
    ForbiddenError,
    InvalidAPIKeyError,
    MissingAPIKeyError,
    TavilyKeylessLimitError,
    UsageLimitExceededError,
)


class TavilySearchError(RuntimeError):
    """Tavily could not return usable results."""


@dataclass(frozen=True)
class TavilyResult:
    """One normalized web result."""

    title: str
    url: str
    content: str
    score: float
    published_date: str | None = None


@dataclass(frozen=True, slots=True)
class TavilyQueryEvent:
    """One incremental query update for live research narration."""

    query: str
    status: Literal["started", "completed", "failed"]
    results: tuple[TavilyResult, ...] = ()
    error_type: str | None = None
    index: int = 0


class TavilySearchClient:
    """Synchronous, cached Tavily search used inside worker threads."""

    def __init__(
        self,
        api_key: str | None,
        *,
        search_depth: str = "advanced",
        max_results: int = 8,
        timeout_seconds: float = 30,
        retries: int = 1,
        client: TavilyClient | None = None,
        cache: BlogCache | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip() or None
        self.search_depth = search_depth
        self.max_results = max_results
        self.timeout_seconds = timeout_seconds
        self.retries = max(0, retries)
        self._cache = cache
        self._client = client
        if self._client is None and self._api_key:
            self._client = TavilyClient(api_key=self._api_key)

    @property
    def available(self) -> bool:
        return self._client is not None

    def search(self, query: str) -> list[TavilyResult]:
        """Run one bounded query, retrying transient failures once."""

        cleaned = " ".join(query.split()).strip()
        if not cleaned:
            return []
        if self._client is None:
            raise TavilySearchError(
                "Web research is not configured. Set TAVILY_API_KEY to enable it."
            )

        def fetch() -> dict[str, list[dict[str, Any]]]:
            return {"results": [asdict(result) for result in self._search_uncached(cleaned)]}

        if self._cache is not None:
            payload = self._cache.get_or_set(
                "tavily",
                {"query": cleaned, "depth": self.search_depth, "results": self.max_results},
                fetch,
                namespace="tavily",
            )
            return normalize_results(payload)
        return self._search_uncached(cleaned)

    def search_many(self, queries: Iterable[str]) -> list[TavilyResult]:
        """Search several queries concurrently and deduplicate URLs."""

        collected: list[tuple[int, TavilyResult]] = []
        seen: set[str] = set()
        for event in self.search_many_stream(queries):
            if event.status != "completed":
                continue
            for result in event.results:
                key = result.url.rstrip("/").lower()
                if key in seen:
                    continue
                seen.add(key)
                collected.append((event.index, result))
        collected.sort(key=lambda item: (-item[1].score, item[0]))
        return [result for _index, result in collected]

    def search_many_stream(self, queries: Iterable[str]) -> Iterator[TavilyQueryEvent]:
        """Yield query starts and results as soon as each query completes."""

        unique = _unique_queries(queries)
        if not unique:
            return
        for index, query in enumerate(unique):
            yield TavilyQueryEvent(query=query, status="started", index=index)

        if len(unique) == 1:
            yield self._query_outcome(unique[0], index=0)
            return

        workers = min(DEFAULT_MAX_WORKERS, len(unique))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(self.search, query): (index, query)
                for index, query in enumerate(unique)
            }
            for future in as_completed(futures):
                index, query = futures[future]
                yield self._query_outcome(query, future, index=index)

    def _query_outcome(
        self,
        query: str,
        future: Any | None = None,
        *,
        index: int = 0,
    ) -> TavilyQueryEvent:
        try:
            results = future.result() if future is not None else self.search(query)
        except TavilySearchError as exc:
            return TavilyQueryEvent(
                query=query,
                status="failed",
                error_type=type(exc).__name__,
                index=index,
            )
        return TavilyQueryEvent(
            query=query,
            status="completed",
            results=tuple(results),
            index=index,
        )

    def _search_uncached(self, query: str) -> list[TavilyResult]:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = self._client.search(
                    query,
                    search_depth=self.search_depth,
                    max_results=self.max_results,
                    include_answer=False,
                    include_raw_content=False,
                    include_images=False,
                    timeout=self.timeout_seconds,
                )
            except _PERMANENT_ERRORS as exc:
                logger.warning("tavily search rejected code=%s", type(exc).__name__, exc_info=False)
                raise TavilySearchError(
                    "Web research was rejected. Check the Tavily configuration."
                ) from None
            except Exception as exc:
                last_error = exc
                if attempt < self.retries:
                    continue
                raise TavilySearchError("Web research could not be completed.") from None
            return normalize_results(response)
        raise TavilySearchError("Web research could not be completed.") from last_error

    def close(self) -> None:
        session = getattr(self._client, "session", None)
        closer = getattr(session, "close", None)
        if callable(closer):
            closer()


def _unique_queries(queries: Iterable[str]) -> list[str]:
    unique: list[str] = []
    for query in queries:
        cleaned = " ".join(query.split()).strip()
        if cleaned and cleaned.lower() not in {item.lower() for item in unique}:
            unique.append(cleaned)
    return unique


def normalize_results(response: object) -> list[TavilyResult]:
    """Convert a Tavily payload into deduplicated, safe result records."""

    if not isinstance(response, dict):
        return []
    raw_results = response.get("results")
    if not isinstance(raw_results, list):
        return []
    seen: set[str] = set()
    normalized: list[TavilyResult] = []
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue
        key = url.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)
        published = item.get("published_date") or item.get("published_at")
        normalized.append(
            TavilyResult(
                title=str(item.get("title") or parsed.netloc)[:300],
                url=url[:2000],
                content=str(item.get("content") or item.get("raw_content") or "")[:4000],
                score=_clamp_score(item.get("score")),
                published_date=str(published)[:40] if published else None,
            )
        )
    return normalized


def build_tavily_client(
    settings: Settings,
    *,
    cache: BlogCache | None = None,
    client: TavilyClient | None = None,
) -> TavilySearchClient:
    """Build the research client from server-side settings."""

    return TavilySearchClient(
        settings.tavily_api_key,
        search_depth=settings.tavily_search_depth,
        max_results=settings.tavily_max_results,
        timeout_seconds=settings.tavily_timeout_seconds,
        retries=1,
        client=client,
        cache=cache if cache is not None else get_blog_cache(settings),
    )


def _clamp_score(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return max(0.0, min(1.0, float(value)))


__all__: Sequence[str] = (
    "TavilyQueryEvent",
    "TavilyResult",
    "TavilySearchClient",
    "TavilySearchError",
    "build_tavily_client",
    "normalize_results",
)
