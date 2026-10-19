"""Safe polling response contracts for background runs."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

RunStatusValue = Literal[
    "queued",
    "running",
    "needs_input",
    "succeeded",
    "failed",
    "interrupted",
]


class RunResponse(BaseModel):
    """Run metadata safe to return without internal plans or storage paths."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    dataset_id: UUID | None
    dataset_version_id: UUID | None
    run_type: str
    status: RunStatusValue
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    summary_json: dict[str, Any] | None
    error_code: str | None
