"""Database schema checks required by the upload persistence boundary."""

from __future__ import annotations

from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..core.errors import DatabaseMigrationRequiredError

_SURFACE_SUPPORT_CACHE: dict[int, bool] = {}

_REQUIRED_DATASET_VERSION_COLUMNS = frozenset(
    {"id", "dataset_id", "version", "kind", "storage_path", "parquet_storage_path"}
)
_REQUIRED_RUN_COLUMNS = frozenset({"id", "project_id", "run_type", "status"})
_INGESTION_RUN_TYPES = frozenset({"profiling", "cleaning", "analysis", "ingestion"})
_REQUIRED_BLOG_TABLES = ("blog_documents", "blog_sources", "blog_images")
_REQUIRED_BLOG_COLUMNS = {
    "blog_documents": frozenset(
        {
            "id",
            "owner_id",
            "project_id",
            "conversation_id",
            "version",
            "status",
            "title",
            "slug",
            "target_word_count",
            "content_markdown",
            "pdf_storage_path",
            "pdf_version",
        }
    ),
    "blog_sources": frozenset({"id", "blog_id", "source_key", "url"}),
    "blog_images": frozenset({"id", "blog_id", "owner_id", "role", "prompt", "status"}),
}


def _check_constraint_contains_ingestion(session: Session) -> bool:
    """Check the run-type constraint using the current database dialect."""

    bind = session.get_bind()
    dialect_name = bind.dialect.name
    if dialect_name == "postgresql":
        try:
            definition = session.scalar(
                text(
                    "select pg_get_constraintdef(oid) "
                    "from pg_constraint "
                    "where conrelid = 'public.runs'::regclass "
                    "and conname = 'runs_run_type_check'"
                )
            )
        except SQLAlchemyError as exc:
            raise DatabaseMigrationRequiredError() from exc
        return isinstance(definition, str) and "ingestion" in definition.lower()

    constraints = inspect(bind).get_check_constraints("runs")
    for constraint in constraints:
        sqltext = constraint.get("sqltext")
        if not isinstance(sqltext, str):
            continue
        normalized = sqltext.lower()
        if "run_type" in normalized and all(
            run_type in normalized for run_type in _INGESTION_RUN_TYPES
        ):
            return True
    return False


def assert_upload_schema(session: Session) -> None:
    """Raise a safe error unless the database supports ingestion persistence."""

    bind = session.get_bind()
    inspector = inspect(bind)
    try:
        if not inspector.has_table("dataset_versions") or not inspector.has_table("runs"):
            raise DatabaseMigrationRequiredError()

        version_columns = {column["name"] for column in inspector.get_columns("dataset_versions")}
        run_columns = {column["name"] for column in inspector.get_columns("runs")}
    except DatabaseMigrationRequiredError:
        raise
    except SQLAlchemyError as exc:
        raise DatabaseMigrationRequiredError() from exc

    if not _REQUIRED_DATASET_VERSION_COLUMNS.issubset(version_columns):
        raise DatabaseMigrationRequiredError()
    if not _REQUIRED_RUN_COLUMNS.issubset(run_columns):
        raise DatabaseMigrationRequiredError()
    if not _check_constraint_contains_ingestion(session):
        raise DatabaseMigrationRequiredError()


def _conversation_surface_supported(bind: Engine) -> bool:
    """Return True when ``conversations.surface`` exists for this engine."""

    cached = _SURFACE_SUPPORT_CACHE.get(id(bind))
    if cached is not None:
        return cached
    try:
        inspector = inspect(bind)
        if not inspector.has_table("conversations"):
            supported = True
        else:
            columns = {column["name"] for column in inspector.get_columns("conversations")}
            supported = "surface" in columns
    except SQLAlchemyError:
        # Do not cache ambiguous inspection failures; let the caller proceed and
        # allow the database/exception mapping to report the real problem.
        return True
    _SURFACE_SUPPORT_CACHE[id(bind)] = supported
    return supported


def conversations_support_surface(session: Session) -> bool:
    """Return True when the conversation table has the ``surface`` column."""

    return _conversation_surface_supported(session.get_bind())


def assert_blog_schema(session: Session) -> None:
    """Raise a safe error unless the database supports blog generation."""

    bind = session.get_bind()
    inspector = inspect(bind)
    try:
        for table in _REQUIRED_BLOG_TABLES:
            if not inspector.has_table(table):
                raise DatabaseMigrationRequiredError()
        conversation_columns = {column["name"] for column in inspector.get_columns("conversations")}
        if "surface" not in conversation_columns:
            raise DatabaseMigrationRequiredError()
        for table, required in _REQUIRED_BLOG_COLUMNS.items():
            columns = {column["name"] for column in inspector.get_columns(table)}
            if not required.issubset(columns):
                raise DatabaseMigrationRequiredError()
    except DatabaseMigrationRequiredError:
        raise
    except SQLAlchemyError as exc:
        raise DatabaseMigrationRequiredError() from exc
    _SURFACE_SUPPORT_CACHE[id(bind)] = True
