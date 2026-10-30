"""Owner-scoped deterministic metric queries."""

from __future__ import annotations

from io import BytesIO
from uuid import UUID

import pyarrow.parquet as pq
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import (
    DatasetNotFoundError,
    DatasetNotReadyError,
    DatasetVersionNotFoundError,
    MetricsUnavailableError,
)
from ...core.ownership import owner_id_for
from ...db.repositories.analytics import AnalyticsRepository
from ...db.repositories.datasets import DatasetRepository
from ...db.session import get_db_session
from ...schemas.analytics import MetricQueryRequest, MetricsQueryResponse
from ...services.analytics import build_metrics_response, normalize_table
from ...services.mapping import mapping_from_json
from ...services.storage import StorageAdapter, get_cleaned_storage

router = APIRouter(prefix="/api/v1/datasets", tags=["metrics"])


@router.post("/{dataset_id}/metrics/query", response_model=MetricsQueryResponse)
def query_metrics(
    dataset_id: UUID,
    request: MetricQueryRequest | None = None,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    cleaned_storage: StorageAdapter = Depends(get_cleaned_storage),
) -> MetricsQueryResponse:
    """Run a bounded, non-LLM metric query and persist its typed result."""

    query = request or MetricQueryRequest()
    owner_id = owner_id_for(user)

    if query.version_id is not None:
        result = DatasetRepository.get_dataset_version_for_owner(
            session,
            dataset_id=dataset_id,
            dataset_version_id=query.version_id,
            owner_id=owner_id,
        )
        if result is None:
            raise DatasetVersionNotFoundError()
    else:
        result = DatasetRepository.get_latest_version_for_owner(
            session,
            dataset_id=dataset_id,
            owner_id=owner_id,
        )
        if result is None:
            raise DatasetNotFoundError()
    dataset, version = result

    if not version.parquet_storage_path:
        raise DatasetNotReadyError()
    try:
        content = cleaned_storage.get(version.parquet_storage_path)
        table = pq.read_table(BytesIO(content))
    except Exception:
        raise MetricsUnavailableError() from None

    mapping, _schema_version, _confirmed_at = mapping_from_json(dataset.column_mapping)
    normalized = normalize_table(table, mapping)
    response = build_metrics_response(
        dataset_id=dataset.id,
        dataset_version_id=version.id,
        dataset_version=version.version,
        version_kind=version.kind,
        table=normalized,
        request=query,
    )
    persisted = AnalyticsRepository.persist_query(
        session,
        dataset=dataset,
        version=version,
        payload=response.model_dump(mode="json"),
        metrics=list(query.metrics),
    )
    return response.model_copy(
        update={"result_id": persisted.id, "computed_at": persisted.created_at}
    )
