"""Bounded, data-only context construction for the analysis agent.

The model receives a schema snapshot and a small aggregate profile. It never
receives full rows, storage paths, or any internal identifier beyond the
dataset/version IDs already required by the tool contracts. Tool outputs (for
example a capped cleaning preview) are the only place where a small sample may
enter a later prompt, and those outputs are already bounded by their schemas.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from ..db.repositories.profiles import ProfileRepository
from ..schemas.agent import SchemaToolPayload
from ..schemas.profiles import DatasetProfile
from .agent_tools import ToolContext, schema_snapshot

MAX_CONTEXT_COLUMNS = 50
MAX_CONTEXT_ANOMALIES = 10


@dataclass(frozen=True)
class AnalysisContext:
    """The bounded prompt payload plus the schema used by the tools."""

    schema: SchemaToolPayload
    profile: dict[str, Any] | None

    def as_prompt_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": self.schema.model_dump(mode="json"),
        }
        if self.profile is not None:
            payload["profile_aggregate"] = self.profile
        return payload

    def as_json(self) -> str:
        return json.dumps(self.as_prompt_payload(), separators=(",", ":"))


def build_analysis_context(
    context: ToolContext,
    version_id: UUID | None = None,
) -> AnalysisContext:
    """Build the only dataset content allowed in a model prompt."""

    snapshot = schema_snapshot(context, version_id)
    return AnalysisContext(
        schema=snapshot,
        profile=_profile_aggregate(context, snapshot.version_id),
    )


def _profile_aggregate(context: ToolContext, version_id: UUID) -> dict[str, Any] | None:
    run = ProfileRepository.get_latest_run(context.session, context.dataset_id, context.owner_id)
    if run is None or run.dataset_version_id != version_id:
        return None
    result = ProfileRepository.get_result_for_run(
        context.session,
        dataset_id=context.dataset_id,
        run_id=run.id,
        owner_id=context.owner_id,
    )
    if result is None:
        return None
    try:
        profile = DatasetProfile.model_validate(result.payload_json)
    except ValidationError:
        return None

    columns: list[dict[str, Any]] = []
    for column in profile.columns[:MAX_CONTEXT_COLUMNS]:
        summary: dict[str, Any] = {
            "name": column.name,
            "inferred_type": column.inferred_type,
            "missing_percent": column.missing_percent,
            "distinct_count": column.distinct_count,
        }
        if column.numeric_summary is not None:
            summary["numeric_summary"] = column.numeric_summary.model_dump(mode="json")
        columns.append(summary)

    return {
        "row_count": profile.row_count,
        "column_count": profile.column_count,
        "missing_value_count": profile.missing_value_count,
        "missing_value_percent": profile.missing_value_percent,
        "duplicate_row_count": profile.duplicate_row_count,
        "columns": columns,
        "anomaly_count": min(len(profile.anomalies), MAX_CONTEXT_ANOMALIES),
    }


__all__ = ["AnalysisContext", "build_analysis_context"]
