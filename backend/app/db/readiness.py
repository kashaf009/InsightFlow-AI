"""Database schema checks required by the upload persistence boundary."""

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..core.errors import DatabaseMigrationRequiredError

_REQUIRED_DATASET_VERSION_COLUMNS = frozenset(
    {"id", "dataset_id", "version", "kind", "storage_path", "parquet_storage_path"}
)
_REQUIRED_RUN_COLUMNS = frozenset({"id", "project_id", "run_type", "status"})
_INGESTION_RUN_TYPES = frozenset({"profiling", "cleaning", "analysis", "ingestion"})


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
