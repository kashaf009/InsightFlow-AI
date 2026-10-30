"""Owner-scoped deterministic validation readback for a dataset."""

from __future__ import annotations

from io import BytesIO
from uuid import UUID

import pyarrow as pa
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import DatasetNotFoundError
from ...core.ownership import owner_id_for
from ...db.repositories.datasets import DatasetRepository
from ...db.session import get_db_session
from ...schemas.validation import DatasetValidationResponse
from ...services.mapping import mapping_from_json
from ...services.storage import StorageAdapter, get_cleaned_storage
from ...services.validation import build_validation

router = APIRouter(prefix="/api/v1/datasets", tags=["validation"])


@router.get("/{dataset_id}/validation", response_model=DatasetValidationResponse)
def get_dataset_validation(
    dataset_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> DatasetValidationResponse:
    """Check the latest version against the owner-confirmed mapping."""

    owner_id = owner_id_for(user)
    result = DatasetRepository.get_latest_version_for_owner(
        session,
        dataset_id=dataset_id,
        owner_id=owner_id,
    )
    if result is None:
        raise DatasetNotFoundError()
    dataset, version = result
    mapping, _schema_version, confirmed_at = mapping_from_json(dataset.column_mapping)
    return build_validation(
        dataset_id=dataset.id,
        version_id=version.id,
        version=version.version,
        version_kind=version.kind,
        row_count=version.row_count,
        mapping=mapping,
        mapping_confirmed=isinstance(confirmed_at, str) and bool(confirmed_at),
        column_types=_read_column_types(cleaned_storage, version.parquet_storage_path),
    )


def _read_column_types(
    storage: StorageAdapter, storage_path: str | None
) -> dict[str, pa.DataType] | None:
    if not storage_path:
        return None
    try:
        schema = pq.read_schema(BytesIO(storage.get(storage_path)))
    except Exception:
        return None
    return {field.name: field.type for field in schema}
