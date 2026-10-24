from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO
from uuid import UUID

import pyarrow.parquet as pq
import pytest
from app.config.settings import Settings
from app.db.base import Base
from app.db.models import AnalysisResult, Dataset, DatasetVersion, Project, Run, RunStatus, RunType
from app.db.repositories.runs import RunRepository
from app.services.run_tasks import process_ingestion_run
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

PROJECT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
DATASET_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
VERSION_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
USER_ID = UUID("11111111-1111-4111-8111-111111111111")


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop(key, None)


@pytest.fixture
def ingestion_fixture() -> Iterator[tuple[Session, object]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add_all(
        [
            Project(id=PROJECT_ID, owner_id=USER_ID, name="Sales"),
            Dataset(
                id=DATASET_ID,
                project_id=PROJECT_ID,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="projects/sales/raw/v1/sales.csv",
                row_count=2,
                column_count=2,
                schema_json={
                    "columns": [{"name": "name"}, {"name": "amount"}],
                    "format": "csv",
                    "content_type": "text/csv",
                    "encoding": "utf-8",
                    "delimiter": ",",
                },
            ),
            DatasetVersion(
                id=VERSION_ID,
                dataset_id=DATASET_ID,
                version=1,
                kind="raw",
                storage_path="projects/sales/raw/v1/sales.csv",
                row_count=2,
            ),
        ]
    )
    session.commit()
    yield session, engine
    session.close()
    engine.dispose()


def test_ingestion_task_writes_derived_parquet_and_preserves_raw(
    ingestion_fixture: tuple[Session, object], monkeypatch
) -> None:
    session, engine = ingestion_fixture
    raw = MemoryStorage()
    derived = MemoryStorage()
    source = b"name,amount\nA-100,001\nA-101,12.50\n"
    raw.objects["projects/sales/raw/v1/sales.csv"] = source
    run = RunRepository.create_queued(
        session,
        PROJECT_ID,
        USER_ID,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
    )
    assert run is not None
    monkeypatch.setattr("app.services.run_tasks.get_engine", lambda _url: engine)

    process_ingestion_run(
        run.id,
        USER_ID,
        Settings(_env_file=None, database_url="sqlite+pysqlite://"),
        raw,
        derived,
    )

    session.expire_all()
    refreshed_run = session.get(type(run), run.id)
    version = session.get(DatasetVersion, VERSION_ID)
    assert refreshed_run is not None
    assert refreshed_run.status == RunStatus.SUCCEEDED.value
    assert refreshed_run.summary_json == {
        "row_count": 2,
        "column_count": 2,
        "format": "parquet",
        "artifact_type": "derived_dataset",
        "artifact_size_bytes": len(next(iter(derived.objects.values()))),
        "version": 1,
    }
    assert version is not None
    assert version.parquet_storage_path == (
        f"projects/{PROJECT_ID}/datasets/{DATASET_ID}/derived/v1/data.parquet"
    )
    assert raw.objects["projects/sales/raw/v1/sales.csv"] == source
    table = pq.read_table(BytesIO(next(iter(derived.objects.values()))))
    assert table.to_pylist() == [
        {"name": "A-100", "amount": "001"},
        {"name": "A-101", "amount": "12.50"},
    ]
    profile_run = session.query(Run).filter(Run.run_type == RunType.PROFILING.value).one()
    assert profile_run.status == RunStatus.SUCCEEDED.value
    profile_result = (
        session.query(AnalysisResult).filter(AnalysisResult.run_id == profile_run.id).one()
    )
    assert profile_result.result_type == "profile"
    assert profile_result.payload_json["row_count"] == 2


def test_ingestion_task_handles_mixed_excel_types(
    ingestion_fixture: tuple[Session, object], monkeypatch
) -> None:
    session, engine = ingestion_fixture
    dataset = session.get(Dataset, DATASET_ID)
    version = session.get(DatasetVersion, VERSION_ID)
    assert dataset is not None
    assert version is not None

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["id", "amount", "active"])
    sheet.append(["A-100", 12.5, True])
    sheet.append(["A-101", "unknown", 1])
    output = BytesIO()
    workbook.save(output)
    workbook.close()

    dataset.source_filename = "sales.xlsx"
    dataset.original_storage_path = "projects/sales/raw/v1/sales.xlsx"
    dataset.row_count = 2
    dataset.column_count = 3
    dataset.schema_json = {
        "columns": [{"name": "id"}, {"name": "amount"}, {"name": "active"}],
        "format": "xlsx",
        "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "encoding": "xlsx-values",
        "worksheet": "Sales",
        "available_worksheets": ["Sales"],
    }
    version.storage_path = dataset.original_storage_path
    version.row_count = 2
    session.commit()

    raw = MemoryStorage()
    derived = MemoryStorage()
    source = output.getvalue()
    raw.objects[version.storage_path] = source
    run = RunRepository.create_queued(
        session,
        PROJECT_ID,
        USER_ID,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
    )
    assert run is not None
    monkeypatch.setattr("app.services.run_tasks.get_engine", lambda _url: engine)

    process_ingestion_run(
        run.id,
        USER_ID,
        Settings(_env_file=None, database_url="sqlite+pysqlite://"),
        raw,
        derived,
    )

    session.expire_all()
    refreshed_run = session.get(type(run), run.id)
    assert refreshed_run is not None
    assert refreshed_run.status == RunStatus.SUCCEEDED.value
    assert raw.objects[version.storage_path] == source
    table = pq.read_table(BytesIO(next(iter(derived.objects.values()))))
    assert table.to_pylist() == [
        {"id": "A-100", "amount": "12.5", "active": "TRUE"},
        {"id": "A-101", "amount": "unknown", "active": "1"},
    ]


def test_ingestion_failure_keeps_raw_and_removes_partial_artifact(
    ingestion_fixture: tuple[Session, object], monkeypatch
) -> None:
    session, engine = ingestion_fixture
    raw = MemoryStorage()
    derived = MemoryStorage()
    raw.objects["projects/sales/raw/v1/sales.csv"] = b"not,a,valid,upload"
    run = RunRepository.create_queued(
        session,
        PROJECT_ID,
        USER_ID,
        dataset_id=DATASET_ID,
        dataset_version_id=VERSION_ID,
    )
    assert run is not None
    monkeypatch.setattr("app.services.run_tasks.get_engine", lambda _url: engine)

    process_ingestion_run(
        run.id,
        USER_ID,
        Settings(_env_file=None, database_url="sqlite+pysqlite://"),
        raw,
        derived,
    )

    session.expire_all()
    refreshed_run = session.get(type(run), run.id)
    version = session.get(DatasetVersion, VERSION_ID)
    assert refreshed_run is not None
    assert refreshed_run.status == RunStatus.FAILED.value
    assert refreshed_run.error_code == "EMPTY_DATASET"
    assert derived.objects == {}
    assert version is not None
    assert version.parquet_storage_path is None
    assert raw.objects["projects/sales/raw/v1/sales.csv"] == b"not,a,valid,upload"
