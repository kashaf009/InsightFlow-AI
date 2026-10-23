"""Owner-scoped canonical column-mapping endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.auth import CurrentUser, get_current_user
from ...core.errors import DatasetNotFoundError, InvalidColumnMappingError
from ...core.ownership import owner_id_for
from ...db.repositories.datasets import DatasetRepository
from ...db.repositories.profiles import ProfileRepository
from ...db.session import get_db_session
from ...schemas.mapping import (
    ColumnMappingResponse,
    ConfirmedMapping,
    ConfirmMappingRequest,
    MappingColumn,
)
from ...services.mapping import (
    MappingCandidate,
    mapping_from_json,
    mapping_to_json,
    suggest_mapping,
)

router = APIRouter(prefix="/api/v1/datasets", tags=["mapping"])


@router.get("/{dataset_id}/column-mapping", response_model=ColumnMappingResponse)
def get_column_mapping(
    dataset_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ColumnMappingResponse:
    """Return conservative suggestions and the owner's confirmed mapping."""

    owner_id = owner_id_for(user)
    dataset_result = DatasetRepository.get_for_owner(session, dataset_id, owner_id)
    if dataset_result is None:
        raise DatasetNotFoundError()
    dataset, _version = dataset_result
    columns = _mapping_columns(dataset, session, owner_id)
    confirmed, schema_version, confirmed_at = mapping_from_json(dataset.column_mapping)
    return _response(dataset_id, columns, confirmed, schema_version, confirmed_at)


@router.put("/{dataset_id}/column-mapping", response_model=ColumnMappingResponse)
def confirm_column_mapping(
    dataset_id: UUID,
    request: ConfirmMappingRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> ColumnMappingResponse:
    """Validate and persist one explicit owner-confirmed mapping."""

    owner_id = owner_id_for(user)
    dataset_result = DatasetRepository.get_for_owner(session, dataset_id, owner_id)
    if dataset_result is None:
        raise DatasetNotFoundError()
    dataset, _version = dataset_result
    columns = _mapping_columns(dataset, session, owner_id)
    valid_columns = {column.name for column in columns}
    mapping_values = request.mapping.model_dump(mode="json")
    selected = [column for column in mapping_values.values() if column is not None]
    unknown = sorted(set(selected) - valid_columns)
    duplicates = sorted({column for column in selected if selected.count(column) > 1})
    if unknown or duplicates:
        raise InvalidColumnMappingError(
            {"unknown_columns": unknown, "duplicate_columns": duplicates}
        )

    confirmed_at = datetime.now(UTC).isoformat()
    stored = mapping_to_json(request.mapping, confirmed_at)
    saved = DatasetRepository.set_column_mapping(
        session,
        dataset_id=dataset_id,
        owner_id=owner_id,
        column_mapping=stored,
    )
    if saved is None:
        raise DatasetNotFoundError()
    return _response(dataset_id, columns, request.mapping, "1.0", confirmed_at)


def _mapping_columns(dataset: Any, session: Session, owner_id: UUID) -> list[MappingColumn]:
    schema = dataset.schema_json if isinstance(dataset.schema_json, dict) else {}
    raw_columns_value = schema.get("columns")
    raw_columns = (
        cast(list[object], raw_columns_value) if isinstance(raw_columns_value, list) else []
    )
    inferred_types = _profiled_types(session, dataset.id, owner_id)
    columns: list[MappingColumn] = []
    for index, raw_column in enumerate(raw_columns, start=1):
        if not isinstance(raw_column, dict) or not isinstance(raw_column.get("name"), str):
            continue
        name = raw_column["name"]
        position = raw_column.get("position", index)
        columns.append(
            MappingColumn(
                name=name,
                position=position if isinstance(position, int) and position >= 1 else index,
                inferred_type=inferred_types.get(name),
            )
        )
    return columns


def _profiled_types(session: Session, dataset_id: UUID, owner_id: UUID) -> dict[str, str]:
    run = ProfileRepository.get_latest_run(session, dataset_id, owner_id)
    if run is None or run.status != "succeeded":
        return {}
    result = ProfileRepository.get_result_for_run(
        session,
        dataset_id=dataset_id,
        run_id=run.id,
        owner_id=owner_id,
    )
    if result is None or not isinstance(result.payload_json, dict):
        return {}
    raw_columns = result.payload_json.get("columns")
    if not isinstance(raw_columns, list):
        return {}
    return {
        item["name"]: item["inferred_type"]
        for item in raw_columns
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and isinstance(item.get("inferred_type"), str)
    }


def _response(
    dataset_id: UUID,
    columns: list[MappingColumn],
    confirmed: ConfirmedMapping,
    schema_version: str,
    confirmed_at: object,
) -> ColumnMappingResponse:
    candidates = [
        MappingCandidate(name=column.name, inferred_type=column.inferred_type) for column in columns
    ]
    return ColumnMappingResponse(
        dataset_id=dataset_id,
        schema_version=schema_version,
        columns=columns,
        suggestions=suggest_mapping(candidates),
        confirmed_mapping=confirmed,
        confirmed_at=_parse_timestamp(confirmed_at),
    )


def _parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
