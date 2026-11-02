"""Hand-built tests for the evidence-linked recommendation contract."""

from __future__ import annotations

from uuid import UUID

import pytest
from app.schemas.recommendations import (
    MAX_RECOMMENDATIONS,
    Recommendation,
    RecommendationAction,
    RecommendationEvidence,
    RecommendationFinding,
    RecommendationInterpretation,
    RecommendationSet,
)
from pydantic import ValidationError

RESULT_ID = UUID("f1111111-1111-4111-8111-111111111111")
RESULT_ID_B = UUID("f2222222-2222-4222-8222-222222222222")


def evidence(result_id: UUID = RESULT_ID) -> dict[str, object]:
    return {
        "result_id": str(result_id),
        "metric": "revenue",
        "label": "Revenue for the selected period",
    }


def recommendation(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": "Investigate the revenue decline",
        "finding": {
            "text": "Revenue was 110.00 in the second period versus 125.00 in the first.",
            "evidence": [evidence()],
        },
        "interpretation": {
            "text": (
                "The decline may be concentrated in one category, "
                "but the data does not establish why."
            ),
        },
        "action": {"text": "Review pricing and availability for the affected category."},
        "confidence": "medium",
        "limitations": ["The data does not establish the cause of the decline."],
    }
    payload.update(overrides)
    return payload


def test_valid_recommendation_separates_facts_hypotheses_and_actions() -> None:
    item = Recommendation.model_validate(recommendation())

    assert isinstance(item.finding, RecommendationFinding)
    assert isinstance(item.interpretation, RecommendationInterpretation)
    assert isinstance(item.action, RecommendationAction)
    assert item.finding.evidence[0].result_id == RESULT_ID
    assert item.action.execution == "advisory_only"
    assert item.action.requires_human_approval is True
    assert item.confidence == "medium"


def test_finding_requires_persisted_evidence() -> None:
    payload = recommendation()
    payload["finding"] = {
        "text": "Revenue declined.",
        "evidence": [],
    }

    with pytest.raises(ValidationError, match="at least 1 item"):
        Recommendation.model_validate(payload)


def test_recommendation_requires_a_limitation() -> None:
    payload = recommendation(limitations=[])

    with pytest.raises(ValidationError, match="at least 1 item"):
        Recommendation.model_validate(payload)


def test_duplicate_evidence_ids_are_rejected() -> None:
    payload = recommendation()
    payload["finding"] = {
        "text": "Revenue declined.",
        "evidence": [evidence(), evidence()],
    }

    with pytest.raises(ValidationError, match="each result ID may appear once"):
        Recommendation.model_validate(payload)


def test_unknown_confidence_is_rejected() -> None:
    with pytest.raises(ValidationError, match="confidence"):
        Recommendation.model_validate(recommendation(confidence="certain"))


def test_extra_fields_are_rejected_everywhere() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        Recommendation.model_validate(recommendation(impact="Revenue will recover by 10%"))

    payload = recommendation()
    payload["finding"] = {
        "text": "Revenue declined.",
        "evidence": [evidence()],
        "caused_by": "pricing",
    }
    with pytest.raises(ValidationError, match="Extra inputs"):
        Recommendation.model_validate(payload)


def test_action_cannot_escape_the_advisory_boundary() -> None:
    with pytest.raises(ValidationError, match="advisory_only"):
        Recommendation.model_validate(
            recommendation(action={"text": "Send the campaign.", "execution": "automatic"})
        )
    with pytest.raises(ValidationError, match="requires_human_approval"):
        Recommendation.model_validate(
            recommendation(action={"text": "Send the campaign.", "requires_human_approval": False})
        )


def test_text_is_normalized_and_cannot_be_blank() -> None:
    payload = recommendation(title="  Investigate   revenue  ")
    payload["limitations"] = ["  The data does not establish the cause.  "]
    item = Recommendation.model_validate(payload)

    assert item.title == "Investigate revenue"
    assert item.limitations == ["The data does not establish the cause."]

    with pytest.raises(ValidationError, match="must not be empty"):
        Recommendation.model_validate(recommendation(title="   "))


def test_evidence_label_is_optional_and_normalized() -> None:
    payload = evidence()
    payload["label"] = "  Revenue   by category "
    parsed = RecommendationEvidence.model_validate(payload)
    assert parsed.label == "Revenue by category"

    payload["label"] = None
    parsed = RecommendationEvidence.model_validate(payload)
    assert parsed.label is None


def test_available_set_requires_items() -> None:
    with pytest.raises(ValidationError, match="available sets require at least one recommendation"):
        RecommendationSet.model_validate({"status": "available", "items": []})


def test_withheld_set_requires_a_count_and_explains_why() -> None:
    withheld = RecommendationSet.model_validate(
        {
            "status": "withheld",
            "items": [],
            "withheld_count": 2,
            "limitations": ["Recommendations were withheld because they were not supported."],
        }
    )
    assert withheld.withheld_count == 2
    assert withheld.items == []

    with pytest.raises(ValidationError, match="withheld sets require a withheld count"):
        RecommendationSet.model_validate(
            {
                "status": "withheld",
                "items": [],
                "withheld_count": 0,
                "limitations": ["Nothing was supported."],
            }
        )


def test_partially_withheld_set_requires_a_limitation() -> None:
    with pytest.raises(ValidationError, match="partially withheld sets require a limitation"):
        RecommendationSet.model_validate(
            {
                "status": "available",
                "items": [recommendation()],
                "withheld_count": 1,
                "limitations": [],
            }
        )


def test_non_available_sets_cannot_carry_items() -> None:
    with pytest.raises(ValidationError, match="must not carry recommendations"):
        RecommendationSet.model_validate(
            {
                "status": "unavailable",
                "items": [recommendation()],
                "limitations": ["No analysis is available."],
            }
        )


def test_unavailable_set_cannot_report_withheld_items() -> None:
    with pytest.raises(ValidationError, match="must not report a withheld count"):
        RecommendationSet.model_validate(
            {
                "status": "unavailable",
                "items": [],
                "withheld_count": 1,
                "limitations": ["No analysis is available."],
            }
        )


def test_recommendation_set_is_bounded() -> None:
    payload = {
        "status": "available",
        "items": [recommendation() for _ in range(MAX_RECOMMENDATIONS + 1)],
    }

    with pytest.raises(ValidationError, match="at most 5 items"):
        RecommendationSet.model_validate(payload)


def test_duplicate_result_ids_across_evidence_are_allowed_per_recommendation() -> None:
    payload = recommendation()
    payload["finding"] = {
        "text": "Revenue was 110.00 versus 125.00.",
        "evidence": [evidence(RESULT_ID), evidence(RESULT_ID_B)],
    }

    item = Recommendation.model_validate(payload)
    assert len(item.finding.evidence) == 2
