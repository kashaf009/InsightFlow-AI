"""Shared PDF rendering and private-cache helpers.

The download endpoint and the post-generation warm-up must build byte-for-byte
the same PDF, so the adapter translation and cache key live here instead of in
one transport layer. Every cache miss renders once, stores the bytes privately,
and records the storage key on the owning document.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db.models import BlogDocument
from ..db.repositories.blog import BlogDocumentRepository, BlogImageRepository, BlogSourceRepository
from .media import image_id_from_uri, read_media
from .pdf import build_blog_pdf

logger = logging.getLogger(__name__)


def storage_key(document: BlogDocument) -> str:
    """Return the version-scoped private object key for one article PDF."""

    return f"blog/{document.owner_id}/{document.id}/article-v{document.version}.pdf"


def filename(document: BlogDocument) -> str:
    """Return a reader-safe download filename."""

    base = (document.slug or document.title or "article").strip().lower()
    safe = re.sub(r"[^a-z0-9_-]+", "-", base).strip("-")[:80] or "article"
    return f"{safe}.pdf"


def document_payload(document: BlogDocument) -> dict[str, Any]:
    """Adapt the persisted row to the renderer's document contract."""

    seo = document.seo_json if isinstance(document.seo_json, dict) else {}
    return {
        "title": document.title,
        "markdown": document.content_markdown or "",
        "meta_description": seo.get("meta_description", ""),
        "seo": seo,
        "mode": document.mode,
        "word_count": document.word_count or 0,
        "reading_time_minutes": document.reading_time_minutes or 1,
        "generated_at": document.updated_at,
    }


def image_resolver(storage: Any, images: list[Any]) -> Any:
    """Resolve logical URIs, image ids, and storage keys to private bytes."""

    by_id = {str(image.id): image for image in images}

    def resolve(key: str) -> bytes | None:
        candidate = key.strip()
        image_id = image_id_from_uri(candidate) or candidate
        image = by_id.get(image_id)
        storage_path = image.storage_path if image is not None and image.storage_path else candidate
        if not storage_path:
            return None
        return read_media(storage, storage_path)

    return resolve


def cached_bytes(storage: Any, document: BlogDocument) -> bytes | None:
    """Return valid cached PDF bytes, or ``None`` when the cache is unusable."""

    if not document.pdf_storage_path or document.pdf_version != document.version:
        return None
    try:
        payload = read_media(storage, document.pdf_storage_path)
    except Exception:
        logger.warning("blog pdf cache read failed", exc_info=False)
        return None
    if payload and payload.startswith(b"%PDF-"):
        return payload
    return None


def render_and_cache(
    session: Session,
    storage: Any,
    document: BlogDocument,
) -> bytes:
    """Render the article and replace the cached PDF for its current version."""

    sources = BlogSourceRepository.list_for_blog(session, document.id)
    images = BlogImageRepository.list_for_blog(session, document.id)
    payload = build_blog_pdf(
        document_payload(document),
        sources,
        images,
        image_bytes_resolver=image_resolver(storage, images),
    )
    key = storage_key(document)
    try:
        storage.put(key, payload, "application/pdf")
    except Exception:
        # Serving the rendered bytes matters more than caching them. A later
        # warm-up can retry without another download.
        logger.warning("blog pdf cache write failed", exc_info=False)
    else:
        BlogDocumentRepository.update_pdf(session, document, key, document.version)
    return payload


def warm(
    session: Session,
    storage: Any,
    document: BlogDocument,
) -> bool:
    """Best-effort warm-up for a ready document; never raises on cache failure."""

    if document.status != "ready" or storage is None:
        return False
    if cached_bytes(storage, document) is not None:
        return True
    try:
        render_and_cache(session, storage, document)
    except Exception:
        logger.warning("blog pdf warm-up failed document=%s", document.id, exc_info=False)
        return False
    return True


@dataclass(frozen=True)
class BackfillReport:
    """Secret-free summary of a one-off cache backfill."""

    candidates: tuple[UUID, ...]
    warmed: int
    failed: int
    applied: bool


def backfill(
    session: Session,
    storage: Any,
    *,
    limit: int = 100,
    apply: bool = False,
) -> BackfillReport:
    """Warm ready articles that have no PDF for their current version.

    Dry-run is the default so operators can inspect the bounded candidate set
    before writing private objects. Individual failures are counted, never
    raised, because one unreadable article must not stop the rest.
    """

    bounded = max(1, min(int(limit), 500))
    statement = (
        select(BlogDocument)
        .where(BlogDocument.status == "ready")
        .where(
            or_(
                BlogDocument.pdf_storage_path.is_(None),
                BlogDocument.pdf_version.is_(None),
                BlogDocument.pdf_version != BlogDocument.version,
            )
        )
        .order_by(BlogDocument.updated_at)
        .limit(bounded)
    )
    documents = list(session.scalars(statement))
    candidates = tuple(document.id for document in documents)
    if not apply:
        return BackfillReport(candidates=candidates, warmed=0, failed=0, applied=False)

    warmed = 0
    failed = 0
    for document in documents:
        try:
            if warm(session, storage, document):
                warmed += 1
            else:
                failed += 1
        except Exception:
            # ``warm`` already swallows renderer failures; this guards storage
            # adapters that raise from an unexpected boundary.
            failed += 1
            logger.warning("blog pdf backfill failed document=%s", document.id, exc_info=False)
    return BackfillReport(candidates=candidates, warmed=warmed, failed=failed, applied=True)


__all__ = [
    "BackfillReport",
    "backfill",
    "cached_bytes",
    "document_payload",
    "filename",
    "image_resolver",
    "render_and_cache",
    "storage_key",
    "warm",
]
