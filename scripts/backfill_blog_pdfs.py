#!/usr/bin/env python3
"""Warm cached PDFs for ready blog articles written before PDF prewarming.

The one-off backfill is bounded and dry-run by default. It renders only ready
articles whose stored PDF version no longer matches the article version, writes
private objects through the configured media bucket, and never prints paths,
tokens, or credentials.

Usage::

    python3 scripts/backfill_blog_pdfs.py
    python3 scripts/backfill_blog_pdfs.py --apply --limit 200

Exit codes: 0 success (including nothing to warm), 2 configuration error.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.blog.pdf_cache import backfill as backfill_missing_pdfs  # noqa: E402
from app.config.settings import Settings  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from app.services.storage import get_storage_for_bucket  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write cached PDFs. Without this flag the script only prints a dry run.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Maximum articles to inspect; values above 500 are clamped.",
    )
    args = parser.parse_args(argv)

    settings = Settings(_env_file=str(BACKEND / ".env"))
    if not settings.resolved_database_url:
        print("No database URL configured in backend/.env.", file=sys.stderr)
        return 2

    storage = get_storage_for_bucket(settings, settings.blog_media_bucket)
    with Session(get_engine(settings.resolved_database_url)) as session:
        report = backfill_missing_pdfs(
            session,
            storage,
            limit=args.limit,
            apply=args.apply,
        )

    if not report.candidates:
        print("No ready articles need a PDF cache backfill.")
        return 0
    if report.applied:
        print(
            f"Warmed {report.warmed} PDF(s); {report.failed} failed "
            f"out of {len(report.candidates)} candidate(s)."
        )
    else:
        print(f"Would warm {len(report.candidates)} article(s); pass --apply to write.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
