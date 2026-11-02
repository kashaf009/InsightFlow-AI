"""Strict contracts for evidence-linked, advisory recommendations.

A recommendation separates three things that must never be blurred:

- a measured **finding** that cites persisted result IDs,
- an **interpretation** that is explicitly a hypothesis, not a measured fact,
- a suggested **action** that is advisory only and needs human approval.

No model in this module can represent an executable action or an impact estimate.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .analytics import MetricName

RECOMMENDATION_VERSION = 1
MAX_RECOMMENDATIONS = 5
MAX_RECOMMENDATION_EVIDENCE = 12
MAX_RECOMMENDATION_LIMITATIONS = 5
MAX_RECOMMENDATION_WITHHELD = 10
MAX_RECOMMENDATION_TITLE_CHARS = 160
MAX_RECOMMENDATION_FINDING_CHARS = 500
MAX_RECOMMENDATION_INTERPRETATION_CHARS = 600
MAX_RECOMMENDATION_ACTION_CHARS = 600
MAX_RECOMMENDATION_LIMITATION_CHARS = 300
MAX_RECOMMENDATION_LABEL_CHARS = 120

Confidence = Literal["low", "medium", "high"]
RecommendationStatus = Literal["available", "withheld", "unavailable"]
ExecutionBoundary = Literal["advisory_only"]

WITHHELD_LIMITATION = (
    "Some recommendations were withheld because they could not be tied to persisted evidence."
)
NO_RECOMMENDATION_LIMITATION = (
    "No evidence-backed recommendation could be generated from the results."
)
NO_ANALYSIS_LIMITATION = (
    "No completed analysis with verified recommendations is available for this dataset."
)
RECOMMENDATION_STEP_FAILED_LIMITATION = (
    "Recommendations were not generated because the recommendation step did not complete."
)

RecommendationText = Annotated[
    str, Field(min_length=1, max_length=MAX_RECOMMENDATION_FINDING_CHARS)
]
LimitationText = Annotated[str, Field(min_length=1, max_length=MAX_RECOMMENDATION_LIMITATION_CHARS)]


def _clean_text(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("text must not be empty")
    return normalized


def _clean_list(values: list[str]) -> list[str]:
    cleaned = [_clean_text(value) for value in values]
    if len(cleaned) != len(set(cleaned)):
        raise ValueError("list values must be unique")
    return cleaned


class RecommendationEvidence(BaseModel):
    """One persisted result that supports a measured finding.

    Only the reference is stored; the values stay in ``analysis_results`` so
    evidence can never drift from the deterministic result it points at.
    """

    model_config = ConfigDict(extra="forbid")

    result_id: UUID
    metric: MetricName | None = None
    label: str | None = Field(default=None, max_length=MAX_RECOMMENDATION_LABEL_CHARS)

    @field_validator("label")
    @classmethod
    def _clean_label(cls, value: str | None) -> str | None:
        return None if value is None else _clean_text(value)


class RecommendationFinding(BaseModel):
    """A measured fact with at least one persisted evidence reference."""

    model_config = ConfigDict(extra="forbid")

    text: RecommendationText
    evidence: list[RecommendationEvidence] = Field(
        min_length=1, max_length=MAX_RECOMMENDATION_EVIDENCE
    )

    @field_validator("text")
    @classmethod
    def _clean_finding(cls, value: str) -> str:
        return _clean_text(value)

    @model_validator(mode="after")
    def _unique_evidence(self) -> RecommendationFinding:
        result_ids = [item.result_id for item in self.evidence]
        if len(result_ids) != len(set(result_ids)):
            raise ValueError("each result ID may appear once per finding")
        return self


class RecommendationInterpretation(BaseModel):
    """A hypothesis about the finding, explicitly not a measured fact."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(min_length=1, max_length=MAX_RECOMMENDATION_INTERPRETATION_CHARS)]

    @field_validator("text")
    @classmethod
    def _clean_interpretation(cls, value: str) -> str:
        return _clean_text(value)


class RecommendationAction(BaseModel):
    """A suggested next step. It is advisory and never executable."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(min_length=1, max_length=MAX_RECOMMENDATION_ACTION_CHARS)]
    execution: ExecutionBoundary = "advisory_only"
    requires_human_approval: Literal[True] = True

    @field_validator("text")
    @classmethod
    def _clean_action(cls, value: str) -> str:
        return _clean_text(value)


class Recommendation(BaseModel):
    """One evidence-linked recommendation with facts, hypothesis and action split."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=1, max_length=MAX_RECOMMENDATION_TITLE_CHARS)]
    finding: RecommendationFinding
    interpretation: RecommendationInterpretation
    action: RecommendationAction
    confidence: Confidence
    limitations: list[LimitationText] = Field(
        min_length=1, max_length=MAX_RECOMMENDATION_LIMITATIONS
    )

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _clean_text(value)

    @field_validator("limitations")
    @classmethod
    def _clean_limitations(cls, values: list[str]) -> list[str]:
        return _clean_list(values)


class RecommendationSet(BaseModel):
    """A bounded recommendation block with an explicit outcome state.

    ``available`` carries verified items, ``withheld`` means every generated item
    was rejected and the limitations explain why, and ``unavailable`` means no
    recommendation generation was attempted (for example no analysis exists).
    """

    model_config = ConfigDict(extra="forbid")

    recommendation_version: Literal[1] = RECOMMENDATION_VERSION
    status: RecommendationStatus
    items: list[Recommendation] = Field(default_factory=list, max_length=MAX_RECOMMENDATIONS)
    withheld_count: int = Field(default=0, ge=0, le=MAX_RECOMMENDATION_WITHHELD)
    limitations: list[LimitationText] = Field(default_factory=list, max_length=10)

    @field_validator("limitations")
    @classmethod
    def _clean_limitations(cls, values: list[str]) -> list[str]:
        return _clean_list(values)

    @model_validator(mode="after")
    def _consistent_status(self) -> RecommendationSet:
        if self.status == "available":
            if not self.items:
                raise ValueError("available sets require at least one recommendation")
        else:
            if self.items:
                raise ValueError("non-available sets must not carry recommendations")
        if self.status == "withheld" and self.withheld_count < 1:
            raise ValueError("withheld sets require a withheld count")
        if self.status == "available" and self.withheld_count > 0 and not self.limitations:
            raise ValueError("partially withheld sets require a limitation")
        if self.status == "unavailable" and self.withheld_count != 0:
            raise ValueError("unavailable sets must not report a withheld count")
        return self


def unavailable_recommendations(
    reason: str = NO_ANALYSIS_LIMITATION,
) -> RecommendationSet:
    """Build the safe empty set used when generation did not happen."""

    return RecommendationSet(status="unavailable", limitations=[reason])


__all__ = [
    "Confidence",
    "ExecutionBoundary",
    "NO_ANALYSIS_LIMITATION",
    "NO_RECOMMENDATION_LIMITATION",
    "RECOMMENDATION_STEP_FAILED_LIMITATION",
    "WITHHELD_LIMITATION",
    "MAX_RECOMMENDATIONS",
    "MAX_RECOMMENDATION_ACTION_CHARS",
    "MAX_RECOMMENDATION_EVIDENCE",
    "MAX_RECOMMENDATION_FINDING_CHARS",
    "MAX_RECOMMENDATION_INTERPRETATION_CHARS",
    "MAX_RECOMMENDATION_LABEL_CHARS",
    "MAX_RECOMMENDATION_LIMITATION_CHARS",
    "MAX_RECOMMENDATION_LIMITATIONS",
    "MAX_RECOMMENDATION_TITLE_CHARS",
    "MAX_RECOMMENDATION_WITHHELD",
    "RECOMMENDATION_VERSION",
    "Recommendation",
    "RecommendationAction",
    "RecommendationEvidence",
    "RecommendationFinding",
    "RecommendationInterpretation",
    "RecommendationSet",
    "RecommendationStatus",
    "unavailable_recommendations",
]
