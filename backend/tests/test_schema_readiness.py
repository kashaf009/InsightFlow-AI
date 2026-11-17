from app.core.errors import DatabaseMigrationRequiredError
from app.db.base import Base
from app.db.readiness import assert_blog_schema, assert_upload_schema
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session


def test_current_schema_supports_ingestion_uploads() -> None:
    engine = create_engine("sqlite+pysqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        assert_upload_schema(session)


def test_stale_schema_is_rejected_before_upload_side_effects() -> None:
    engine = create_engine("sqlite+pysqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                "create table dataset_versions ("
                "id varchar primary key, dataset_id varchar not null, version integer not null, "
                "kind varchar not null, storage_path varchar not null, row_count integer)"
            )
        )
        connection.execute(
            text(
                "create table runs ("
                "id varchar primary key, project_id varchar not null, run_type varchar not null, "
                "status varchar not null, "
                "constraint runs_run_type_check "
                "check (run_type in ('profiling', 'cleaning', 'analysis')))"
            )
        )

    with Session(engine) as session:
        try:
            assert_upload_schema(session)
        except DatabaseMigrationRequiredError as exc:
            assert exc.code == "DATABASE_MIGRATION_REQUIRED"
        else:
            raise AssertionError("stale upload schema was accepted")


def test_current_schema_supports_blog_generation() -> None:
    engine = create_engine("sqlite+pysqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        assert_blog_schema(session)
        assert (
            session.scalar(
                text(
                    "select count(*) from pragma_table_info('conversations') where name = 'surface'"
                )
            )
            == 1
        )


def test_stale_schema_is_rejected_before_blog_generation() -> None:
    engine = create_engine("sqlite+pysqlite://")
    with engine.begin() as connection:
        # Conversations exist but predate the surface discriminator; blog
        # tables are absent entirely.
        connection.execute(
            text(
                "create table conversations ("
                "id varchar primary key, project_id varchar not null, owner_id varchar not null, "
                "title varchar, status varchar not null)"
            )
        )

    with Session(engine) as session:
        try:
            assert_blog_schema(session)
        except DatabaseMigrationRequiredError as exc:
            assert exc.code == "DATABASE_MIGRATION_REQUIRED"
        else:
            raise AssertionError("stale blog schema was accepted")
