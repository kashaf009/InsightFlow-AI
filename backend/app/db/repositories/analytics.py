"""Owner-scoped persistence for deterministic metrics queries."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import AnalysisResult, Dataset, DatasetVersion, Run, RunStatus, RunType


class AnalyticsRepository:
    """Store one succeeded analysis run and its typed result per query."""

    @staticmethod
    def persist_query(
        session: Session,
        *,
        dataset: Dataset,
        version: DatasetVersion,
        payload: dict[str, Any],
        metrics: list[str],
        commit: bool = True,
    ) -> AnalysisResult:
        run = Run(
            project_id=dataset.project_id,
            dataset_id=dataset.id,
            dataset_version_id=version.id,
            run_type=RunType.ANALYSIS.value,
            status=RunStatus.SUCCEEDED.value,
            request_text="deterministic metrics query",
            summary_json={
                "metric_version": payload.get("metric_version"),
                "metrics": metrics,
                "row_count": payload.get("row_count"),
            },
        )
        session.add(run)
        session.flush()
        result = AnalysisResult(
            dataset_id=dataset.id,
            run_id=run.id,
            result_type="metrics_query",
            payload_json=payload,
        )
        session.add(result)
        if commit:
            session.commit()
            session.refresh(result)
        else:
            session.flush()
        return result
