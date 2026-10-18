"""Typed contracts for the upload-validation boundary."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class UploadFormat(StrEnum):
    """File formats supported by the first ingestion boundary."""

    CSV = "csv"
    XLSX = "xlsx"


class UploadCheckStatus(StrEnum):
    """The result of one safe upload check."""

    PASSED = "passed"
    NOT_APPLICABLE = "not_applicable"


class UploadCheck(BaseModel):
    """A user-safe check result suitable for a later upload response."""

    model_config = ConfigDict(frozen=True)

    name: str
    status: UploadCheckStatus
    detail: str


class UploadValidationResult(BaseModel):
    """Validated metadata; the source bytes are intentionally not included."""

    model_config = ConfigDict(frozen=True)

    filename: str
    format: UploadFormat
    content_type: str
    size_bytes: int = Field(ge=1)
    row_count: int = Field(ge=1)
    column_count: int = Field(ge=1)
    columns: tuple[str, ...]
    encoding: str
    delimiter: str | None = None
    worksheet: str | None = None
    available_worksheets: tuple[str, ...] = ()
    checks: tuple[UploadCheck, ...]
