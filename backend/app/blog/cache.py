"""Deterministic two-layer cache for blog research and generation stages.

Research and generation are the expensive, flaky parts of the pipeline, so the
same inputs must not hit the model twice. The cache uses a canonical JSON key,
an in-process LRU for hot entries, and atomic JSON files for persistence.

Nothing here is authoritative: a corrupted, expired, oversized or unreadable
entry is dropped and the producer runs again.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..config.settings import Settings

logger = logging.getLogger(__name__)

HOUR_SECONDS = 60 * 60
DAY_SECONDS = 24 * HOUR_SECONDS
CACHE_TTLS: dict[str, int] = {
    "tavily": DAY_SECONDS,
    "research": DAY_SECONDS,
    "plan": 7 * DAY_SECONDS,
    "draft": 7 * DAY_SECONDS,
    "final": 30 * DAY_SECONDS,
}
DEFAULT_TTL_SECONDS = 7 * DAY_SECONDS
MAX_ENTRY_BYTES = 1_000_000
MAX_ENTRIES = 500
_LRU_SIZE = 64


def canonical_json(payload: Any) -> str:
    """Serialize a payload so dict ordering can never change the cache key."""

    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def make_cache_key(kind: str, payload: Any) -> str:
    """Return a stable SHA-256 key for one kind and canonical payload."""

    document = {"kind": kind, "payload": payload}
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()


class BlogCache:
    """File-backed cache with an LRU read layer and namespaced invalidation."""

    def __init__(
        self,
        root: str | Path,
        *,
        max_entry_bytes: int = MAX_ENTRY_BYTES,
        max_entries: int = MAX_ENTRIES,
        lru_size: int = _LRU_SIZE,
        default_ttl_seconds: int = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.root = Path(root).expanduser()
        self.max_entry_bytes = max_entry_bytes
        self.max_entries = max_entries
        self.lru_size = lru_size
        self.default_ttl_seconds = max(int(default_ttl_seconds), 1)
        self._clock = clock
        self._lru: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self._key_locks: dict[str, threading.Lock] = {}
        self._key_locks_lock = threading.Lock()

    # -- public API --------------------------------------------------------

    def get(self, kind: str, payload: Any) -> Any | None:
        """Return a fresh cached payload or ``None`` on a miss."""

        found, value = self._lookup(kind, payload)
        return value if found else None

    def _lookup(self, kind: str, payload: Any) -> tuple[bool, Any]:
        """Distinguish a cached ``None`` from an absent or expired entry."""

        key = make_cache_key(kind, payload)
        with self._lock:
            hot = self._lru.get(key)
            if hot is not None:
                expires_at, value = hot
                if expires_at > self._clock():
                    self._lru.move_to_end(key)
                    return True, value
                del self._lru[key]
        entry = self._read_entry(key)
        if entry is None:
            return False, None
        return True, self._remember(key, entry["expires_at"], entry["payload"])

    def set(
        self,
        kind: str,
        payload: Any,
        value: Any,
        *,
        ttl_seconds: int | None = None,
        namespace: str | None = None,
    ) -> None:
        """Persist one payload without raising on a best-effort failure."""

        key = make_cache_key(kind, payload)
        ttl = self._ttl_for(kind, ttl_seconds)
        now = self._clock()
        entry = {
            "key": key,
            "namespace": namespace,
            "created_at": now,
            "expires_at": now + ttl,
            "payload": value,
        }
        try:
            encoded = json.dumps(entry, ensure_ascii=False).encode("utf-8")
        except (TypeError, ValueError):
            logger.debug("blog cache skipped non-serializable entry kind=%s", kind)
            self._drop(key)
            return
        if len(encoded) > self.max_entry_bytes:
            logger.debug("blog cache skipped oversized entry kind=%s bytes=%s", kind, len(encoded))
            self._drop(key)
            return
        self._remember(key, entry["expires_at"], value)
        path = self._path_for(key)
        temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(encoded)
            os.replace(temporary, path)
        except OSError:
            logger.debug("blog cache write failed kind=%s", kind, exc_info=False)
            with self._lock:
                self._lru.pop(key, None)
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            return
        self._prune_if_needed()

    def get_or_set[T](
        self,
        kind: str,
        payload: Any,
        producer: Callable[[], T],
        *,
        ttl_seconds: int | None = None,
        namespace: str | None = None,
        force_refresh: bool = False,
    ) -> T:
        """Return a cached value or run the producer once and cache its result."""

        if not force_refresh:
            found, cached = self._lookup(kind, payload)
            if found:
                return cached
        key = make_cache_key(kind, payload)
        with self._lock_for_key(key):
            if not force_refresh:
                found, cached = self._lookup(kind, payload)
                if found:
                    return cached
            value = producer()
            self.set(kind, payload, value, ttl_seconds=ttl_seconds, namespace=namespace)
            return value

    def invalidate(self, namespace: str) -> int:
        """Delete every entry written under one namespace."""

        removed = 0
        with self._lock:
            self._lru.clear()
        for path in self._entry_paths():
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(entry, dict) and entry.get("namespace") == namespace:
                try:
                    path.unlink()
                    removed += 1
                except OSError:
                    logger.debug("blog cache invalidate failed", exc_info=False)
        return removed

    def clear(self) -> int:
        """Delete every cache entry and return how many files were removed."""

        removed = 0
        with self._lock:
            self._lru.clear()
        for path in self._entry_paths():
            try:
                path.unlink()
                removed += 1
            except OSError:
                logger.debug("blog cache clear failed", exc_info=False)
        return removed

    def prune(self) -> int:
        """Drop expired or corrupted entries and enforce the entry cap.

        Called once on startup so files left behind by an earlier run do not
        accumulate until their keys happen to be read again.
        """

        removed = 0
        for path in self._entry_paths():
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._safe_unlink(path)
                removed += 1
                continue
            expires_at = entry.get("expires_at") if isinstance(entry, dict) else None
            if (
                not isinstance(entry, dict)
                or "payload" not in entry
                or not isinstance(expires_at, (int, float))
                or expires_at <= self._clock()
            ):
                self._safe_unlink(path)
                removed += 1
        remaining = len(self._entry_paths())
        self._prune_if_needed()
        return removed + max(0, remaining - len(self._entry_paths()))

    # -- internals ---------------------------------------------------------

    def _ttl_for(self, kind: str, ttl_seconds: int | None) -> int:
        value = (
            ttl_seconds
            if ttl_seconds is not None
            else CACHE_TTLS.get(kind, self.default_ttl_seconds)
        )
        try:
            return max(int(value), 1)
        except (TypeError, ValueError):
            return self.default_ttl_seconds

    def _lock_for_key(self, key: str) -> threading.Lock:
        with self._key_locks_lock:
            return self._key_locks.setdefault(key, threading.Lock())

    def _drop(self, key: str) -> None:
        """Remove a key from both layers after an unusable write."""

        with self._lock:
            self._lru.pop(key, None)
        self._safe_unlink(self._path_for(key))

    def _path_for(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def _entry_paths(self) -> list[Path]:
        if not self.root.is_dir():
            return []
        return list(self.root.glob("*/*.json"))

    def _read_entry(self, key: str) -> dict[str, Any] | None:
        path = self._path_for(key)
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            return None
        try:
            entry = json.loads(raw)
        except ValueError:
            logger.debug("blog cache ignored corrupted entry")
            self._safe_unlink(path)
            return None
        if not isinstance(entry, dict) or "payload" not in entry:
            self._safe_unlink(path)
            return None
        expires_at = entry.get("expires_at")
        if not isinstance(expires_at, (int, float)) or expires_at <= self._clock():
            self._safe_unlink(path)
            return None
        return entry

    def _remember(self, key: str, expires_at: float, value: Any) -> Any:
        with self._lock:
            self._lru[key] = (expires_at, value)
            self._lru.move_to_end(key)
            while len(self._lru) > self.lru_size:
                self._lru.popitem(last=False)
        return value

    def _prune_if_needed(self) -> None:
        paths = self._entry_paths()
        if len(paths) <= self.max_entries:
            return
        stamped: list[tuple[float, Path]] = []
        for path in paths:
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
                created = entry.get("created_at") if isinstance(entry, dict) else None
                stamped.append((float(created or 0.0), path))
            except (OSError, ValueError, TypeError):
                stamped.append((0.0, path))
        stamped.sort(key=lambda item: item[0])
        for _, path in stamped[: len(stamped) - self.max_entries]:
            self._safe_unlink(path)

    @staticmethod
    def _safe_unlink(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


@lru_cache
def _cache_for_settings(root: str, default_ttl_seconds: int) -> BlogCache:
    return BlogCache(root, default_ttl_seconds=default_ttl_seconds)


def get_blog_cache(settings: Settings) -> BlogCache:
    """Return the process cache for the configured root and default TTL."""

    return _cache_for_settings(
        str(Path(settings.blog_cache_dir).expanduser()),
        settings.blog_cache_ttl_hours * HOUR_SECONDS,
    )


def reset_blog_cache() -> None:
    """Drop cached instances; used by tests and configuration reloads."""

    _cache_for_settings.cache_clear()
