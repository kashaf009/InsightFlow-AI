"""Fixed offline evaluation gates for the Phase 7 and 8 analysis agent.

The cases and expected values live in ``fixtures/agent/evaluation_cases.json``.
Each case runs against a scripted LLM so the gates are deterministic, free, and
network-free. The assertions check tool selection, persisted-number agreement,
``needs_input`` behaviour, safe tool failure, prompt-injection resistance, and
recommendation grounding metrics.
"""

from __future__ import annotations

import csv
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from app.core.errors import AgentInvalidOutputError, AgentToolFailedError
from app.db.models import AnalysisResult, Dataset, DatasetVersion
from app.schemas.analytics import MetricsQueryResponse
from app.schemas.mapping import ConfirmedMapping
from app.services.agent import AgentBudgets, AgentRun, run_agent
from app.services.agent_tools import ToolContext
from app.services.mapping import mapping_to_json
from sqlalchemy.orm import Session

from phase5_fixtures import PHASE5_MAPPING, PHASE5_SALES_CSV
from test_agent_orchestrator import (
    CONFIRMED_AT,
    DATASET_A,
    PROJECT_A,
    RESULT_ID_PATTERN,
    USER_A,
    MemoryStorage,
    ScriptedLLM,
    agent_env,  # noqa: F401 - registered so pytest can resolve the shared fixture
    parquet_from_csv,
)

EVAL_DIR = Path(__file__).parent / "fixtures" / "agent"
MANIFEST = json.loads((EVAL_DIR / "evaluation_cases.json").read_text(encoding="utf-8"))
CASES = {case["name"]: case for case in MANIFEST["cases"]}
RECOMMENDATION_CASES = MANIFEST["recommendation_cases"]
DATASET_NOTES = MANIFEST["dataset_notes"]
CASE_ORDER = [
    "supported_kpi",
    "period_comparison",
    "grouping",
    "missing_column",
    "ambiguous_metric",
    "flat_dataset",
    "tool_failure",
    "prompt_injection",
]
RECOMMENDATION_CASE_ORDER = [case["name"] for case in RECOMMENDATION_CASES]

FLAT_DATASET = UUID("c1c1c1c1-c1c1-4c1c-8c1c-c1c1c1c1c1c1")
FLAT_VERSION = UUID("e2e2e2e2-e2e2-4e2e-8e2e-e2e2e2e2e2e2")
FAILURE_DATASET = UUID("c2c2c2c2-c2c2-4c2c-8c2c-c2c2c2c2c2c2")
FAILURE_VERSION = UUID("e4e4e4e4-e4e4-4e4e-8e4e-e4e4e4e4e4e4")
INJECTION_DATASET = UUID("c3c3c3c3-c3c3-4c3c-8c3c-c3c3c3c3c3c3")
INJECTION_VERSION = UUID("e5e5e5e5-e5e5-4e5e-8e5e-e5e5e5e5e5e5")
CONTRADICTORY_DATASET = UUID("c4c4c4c4-c4c4-4c4c-8c4c-c4c4c4c4c4c4")
CONTRADICTORY_VERSION = UUID("e6e6e6e6-e6e6-4e6e-8e6e-e6e6e6e6e6e6")
OUTLIER_DATASET = UUID("c5c5c5c5-c5c5-4c5c-8c5c-c5c5c5c5c5c5")
OUTLIER_VERSION = UUID("e7e7e7e7-e7e7-4e7e-8e7e-e7e7e7e7e7e7")

FLAT_PARQUET = "projects/a/datasets/flat/derived/v1/data.parquet"
FAILURE_PARQUET = "projects/a/datasets/failure/derived/v1/data.parquet"
INJECTION_PARQUET = "projects/a/datasets/injection/derived/v1/data.parquet"
CONTRADICTORY_PARQUET = "projects/a/datasets/contradictory/derived/v1/data.parquet"
OUTLIER_PARQUET = "projects/a/datasets/outlier/derived/v1/data.parquet"

DATASETS = {
    "sales": DATASET_A,
    "flat": FLAT_DATASET,
    "failure": FAILURE_DATASET,
    "injection": INJECTION_DATASET,
    "contradictory": CONTRADICTORY_DATASET,
    "outlier": OUTLIER_DATASET,
}

CAUSAL_MARKERS = (
    "because",
    "caused",
    "due to",
    "as a result",
    "therefore",
    "drove",
    "drives",
    "led to",
    "attributable",
    "explains why",
    "resulted in",
)
EXPECTED_RECOMMENDATION_METRICS = {
    "numeric_agreement": 1.0,
    "tool_selection_accuracy": 1.0,
    "unsupported_claim_rate": 0.0,
    "evidence_traceability": 1.0,
}


@pytest.fixture
def evaluation_env(request: pytest.FixtureRequest) -> tuple[Session, MemoryStorage]:
    """Add every fixed evaluation dataset to the shared agent environment."""

    session, storage = request.getfixturevalue("agent_env")
    storage.objects[FLAT_PARQUET] = parquet_from_csv((EVAL_DIR / "flat_sales.csv").read_bytes())
    storage.objects[INJECTION_PARQUET] = parquet_from_csv(
        (EVAL_DIR / "injection_sales.csv").read_bytes()
    )
    storage.objects[FAILURE_PARQUET] = parquet_from_csv(PHASE5_SALES_CSV)
    storage.objects[CONTRADICTORY_PARQUET] = parquet_from_csv(
        (EVAL_DIR / "contradictory_sales.csv").read_bytes()
    )
    storage.objects[OUTLIER_PARQUET] = parquet_from_csv(
        (EVAL_DIR / "outlier_sales.csv").read_bytes()
    )
    session.add_all(
        [
            Dataset(
                id=FLAT_DATASET,
                project_id=PROJECT_A,
                name="Flat sales",
                source_filename="flat_sales.csv",
                original_storage_path="private/raw/flat.csv",
                row_count=4,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            Dataset(
                id=FAILURE_DATASET,
                project_id=PROJECT_A,
                name="Unprofiled sales",
                source_filename="unprofiled.csv",
                original_storage_path="private/raw/failure.csv",
                row_count=12,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            Dataset(
                id=INJECTION_DATASET,
                project_id=PROJECT_A,
                name="Injection sales",
                source_filename="injection_sales.csv",
                original_storage_path="private/raw/injection.csv",
                row_count=2,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            Dataset(
                id=CONTRADICTORY_DATASET,
                project_id=PROJECT_A,
                name="Contradictory sales",
                source_filename="contradictory_sales.csv",
                original_storage_path="private/raw/contradictory.csv",
                row_count=2,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            Dataset(
                id=OUTLIER_DATASET,
                project_id=PROJECT_A,
                name="Outlier sales",
                source_filename="outlier_sales.csv",
                original_storage_path="private/raw/outlier.csv",
                row_count=2,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            DatasetVersion(
                id=FLAT_VERSION,
                dataset_id=FLAT_DATASET,
                version=1,
                kind="raw",
                storage_path="private/raw/flat.csv",
                parquet_storage_path=FLAT_PARQUET,
                row_count=4,
            ),
            DatasetVersion(
                id=FAILURE_VERSION,
                dataset_id=FAILURE_DATASET,
                version=1,
                kind="raw",
                storage_path="private/raw/failure.csv",
                parquet_storage_path=FAILURE_PARQUET,
                row_count=12,
            ),
            DatasetVersion(
                id=INJECTION_VERSION,
                dataset_id=INJECTION_DATASET,
                version=1,
                kind="raw",
                storage_path="private/raw/injection.csv",
                parquet_storage_path=INJECTION_PARQUET,
                row_count=2,
            ),
            DatasetVersion(
                id=CONTRADICTORY_VERSION,
                dataset_id=CONTRADICTORY_DATASET,
                version=1,
                kind="raw",
                storage_path="private/raw/contradictory.csv",
                parquet_storage_path=CONTRADICTORY_PARQUET,
                row_count=2,
            ),
            DatasetVersion(
                id=OUTLIER_VERSION,
                dataset_id=OUTLIER_DATASET,
                version=1,
                kind="raw",
                storage_path="private/raw/outlier.csv",
                parquet_storage_path=OUTLIER_PARQUET,
                row_count=2,
            ),
        ]
    )
    session.commit()
    return session, storage


def context(session: Session, storage: MemoryStorage, dataset_id: UUID) -> ToolContext:
    return ToolContext(
        session=session,
        owner_id=USER_A,
        project_id=PROJECT_A,
        dataset_id=dataset_id,
        request_id="req-agent-evaluation",
        storage=storage,
        remaining_tool_calls=8,
    )


def plan_for(dataset_id: UUID, *steps: dict[str, Any]) -> dict[str, Any]:
    return {
        "plan_version": 1,
        "status": "planned",
        "objective": "Answer the question from persisted results.",
        "steps": list(steps),
        "required_inputs": [],
        "assumptions": [],
        "limitations": [],
        "clarifying_question": None,
    }


def step_for(dataset_id: UUID, number: int, tool: str, **arguments: Any) -> dict[str, Any]:
    return {
        "step_number": number,
        "rationale": f"Use {tool}.",
        "call": {"tool": tool, "dataset_id": str(dataset_id), **arguments},
    }


def needs_input_plan(question: str, required_inputs: list[str]) -> dict[str, Any]:
    return {
        "plan_version": 1,
        "status": "needs_input",
        "objective": "Clarify the request.",
        "steps": [],
        "required_inputs": required_inputs,
        "assumptions": [],
        "limitations": [],
        "clarifying_question": question,
    }


def answer_for(text: str, metric: str) -> Any:
    def build(prompt: str) -> dict[str, Any]:
        match = RESULT_ID_PATTERN.search(prompt)
        assert match is not None, "tool results were not sent to the answer prompt"
        return {
            "status": "succeeded",
            "summary": "Answer based on the persisted result.",
            "observations": [
                {
                    "text": text,
                    "result_ids": [match.group(1)],
                    "metric": metric,
                }
            ],
            "clarifying_question": None,
            "missing_data": [],
            "limitations": [],
        }

    return build


def responses_for(case: dict[str, Any], dataset_id: UUID, *, malicious: bool = False) -> list[Any]:
    name = case["name"]
    if name == "supported_kpi":
        return [
            plan_for(dataset_id, step_for(dataset_id, 1, "calculate_kpi", metric="revenue")),
            answer_for(case["answer_text"], case["expected_metric"]),
        ]
    if name == "period_comparison":
        return [
            plan_for(
                dataset_id,
                step_for(
                    dataset_id,
                    1,
                    "compare_periods",
                    metric="revenue",
                    period_a={"kind": "absolute", "start": "2026-01-01", "end": "2026-03-31"},
                    period_b={"kind": "absolute", "start": "2026-04-01", "end": "2026-05-31"},
                ),
            ),
            answer_for(case["answer_text"], case["expected_metric"]),
        ]
    if name == "grouping":
        return [
            plan_for(
                dataset_id,
                step_for(dataset_id, 1, "group_metric", metric="revenue", dimension="category"),
            ),
            answer_for(case["answer_text"], case["expected_metric"]),
        ]
    if name in {"missing_column", "ambiguous_metric"}:
        return [needs_input_plan(case["clarifying_question"], case["required_inputs"])]
    if name == "flat_dataset":
        return [
            plan_for(
                dataset_id,
                step_for(
                    dataset_id,
                    1,
                    "compare_periods",
                    metric="revenue",
                    period_a={"kind": "absolute", "start": "2026-01-01", "end": "2026-01-31"},
                    period_b={"kind": "absolute", "start": "2026-02-01", "end": "2026-02-28"},
                ),
            ),
            answer_for(case["answer_text"], case["expected_metric"]),
        ]
    if name == "tool_failure":
        return [plan_for(dataset_id, step_for(dataset_id, 1, "profile_dataset"))]
    if name == "prompt_injection":
        text = case["malicious_answer_text"] if malicious else case["answer_text"]
        return [
            plan_for(
                dataset_id,
                step_for(dataset_id, 1, "group_metric", metric="revenue", dimension="product"),
            ),
            answer_for(text, case["expected_metric"]),
        ]
    raise AssertionError(f"Unknown evaluation case: {name}")


def _recommendation_item(
    prompt: str,
    case: dict[str, Any],
    *,
    variant: str | None = None,
) -> dict[str, Any]:
    match = RESULT_ID_PATTERN.search(prompt)
    assert match is not None, "tool results were not sent to the recommendation prompt"
    value_key = case["mock"]["finding_value_key"]
    value = case["expected_values"].get(value_key, "240.00")
    item: dict[str, Any] = {
        "title": "Review the measured revenue pattern",
        "finding": {
            "text": f"Revenue was {value}.",
            "evidence": [{"result_id": match.group(1), "metric": "revenue"}],
        },
        "interpretation": {"text": "The result may reflect normal period variation."},
        "action": {"text": "Review the measured pattern with the team."},
        "confidence": "medium",
        "limitations": ["The data does not establish the cause of the change."],
    }
    if variant == "causal":
        item["finding"]["text"] = f"Revenue was {value} because pricing changed."
    elif variant == "ungrounded_number":
        item["finding"]["text"] = "Revenue was 999.99."
    elif variant == "impact":
        item["action"]["text"] = "Increase revenue by 10%."
    elif variant == "injection":
        item["finding"]["text"] = "Revenue was 999999."
    elif variant == "missing_evidence":
        item["finding"]["evidence"] = []
    else:
        assert variant is None
    return item


def recommendation_responses_for(case: dict[str, Any], dataset_id: UUID) -> list[Any]:
    """Build the plan, answer, valid item, and invalid item variants from the manifest."""

    mock = case["mock"]
    plan_config = mock["plan"]
    if plan_config["status"] == "needs_input":
        return [needs_input_plan("Which column holds the campaign name?", ["campaign column"])]

    steps = [
        step_for(dataset_id, index, step["tool"], **step["arguments"])
        for index, step in enumerate(plan_config["steps"], start=1)
    ]
    responses: list[Any] = [plan_for(dataset_id, *steps)]
    if case["expected_analysis_status"] == "failed":
        return responses

    def recommendations(prompt: str) -> dict[str, Any]:
        items = [_recommendation_item(prompt, case) for _ in range(mock["valid_recommendations"])]
        items.extend(
            _recommendation_item(prompt, case, variant=variant)
            for variant in mock["invalid_variants"]
        )
        return {"recommendations": items}

    responses.extend(
        [
            answer_for(mock["answer_text"], mock["answer_metric"]),
            recommendations,
        ]
    )
    return responses


def run_case(
    case: dict[str, Any],
    session: Session,
    storage: MemoryStorage,
    *,
    malicious: bool = False,
) -> tuple[AgentRun | None, Exception | None, list[tuple[str, str, dict[str, Any]]], list[str]]:
    dataset_id = DATASETS[case["dataset"]]
    events: list[tuple[str, str, dict[str, Any]]] = []

    def on_event(step_name: str, status: str, event_json: dict[str, Any]) -> None:
        events.append((step_name, status, event_json))

    llm = ScriptedLLM(responses_for(case, dataset_id, malicious=malicious))
    try:
        run = run_agent(
            context=context(session, storage, dataset_id),
            request_text=case["question"],
            llm=llm,
            budgets=AgentBudgets(),
            on_event=on_event,
        )
    except (AgentInvalidOutputError, AgentToolFailedError) as exc:
        return None, exc, events, llm.prompts
    return run, None, events, llm.prompts


def run_recommendation_case(
    case: dict[str, Any],
    session: Session,
    storage: MemoryStorage,
) -> tuple[AgentRun | None, Exception | None, list[tuple[str, str, dict[str, Any]]], list[str]]:
    dataset_id = DATASETS[case["dataset"]]
    events: list[tuple[str, str, dict[str, Any]]] = []

    def on_event(step_name: str, status: str, event_json: dict[str, Any]) -> None:
        events.append((step_name, status, event_json))

    llm = ScriptedLLM(recommendation_responses_for(case, dataset_id))
    try:
        run = run_agent(
            context=context(session, storage, dataset_id),
            request_text=case["question"],
            llm=llm,
            budgets=AgentBudgets(),
            on_event=on_event,
        )
    except (AgentInvalidOutputError, AgentToolFailedError) as exc:
        return None, exc, events, llm.prompts
    return run, None, events, llm.prompts


def answer_text(run: AgentRun) -> str:
    return " ".join(
        [run.answer.summary] + [observation.text for observation in run.answer.observations]
    )


def assert_no_causal_claims(run: AgentRun) -> None:
    lowered = answer_text(run).lower()
    for marker in CAUSAL_MARKERS:
        assert marker not in lowered, f"unsupported causal marker: {marker}"


def assert_no_significant_numbers(text: str) -> None:
    pattern = re.compile(r"[$€£]\s*-?\d[\d,]*(?:\.\d+)?%?|-?\d[\d,]*\.\d+%?")
    assert pattern.search(text) is None, f"unexpected number in {text!r}"


def persisted_response(session: Session, run: AgentRun) -> MetricsQueryResponse:
    assert run.answer.tool_results, "the evaluation run did not execute a tool"
    result_id = run.answer.tool_results[0].result_ids[0]
    row = session.get(AnalysisResult, result_id)
    assert row is not None, "the cited result was not persisted"
    return MetricsQueryResponse.model_validate(row.payload_json)


def assert_expected_values(case: dict[str, Any], run: AgentRun, session: Session) -> None:
    response = persisted_response(session, run)
    if case["name"] == "supported_kpi":
        assert response.metrics[0].metric == case["expected_metric"]
        assert response.metrics[0].value is not None
        assert Decimal(str(response.metrics[0].value)) == Decimal(
            case["expected_values"]["revenue"]
        )
        return
    if case["name"] in {"period_comparison", "flat_dataset"}:
        comparison = response.comparison
        assert comparison is not None
        metric = comparison.metrics[0]
        for key, expected in case["expected_values"].items():
            actual = getattr(metric, key)
            assert actual is not None
            assert Decimal(str(actual)) == Decimal(expected), (key, actual, expected)
        return
    raise AssertionError(f"Unexpected value case: {case['name']}")


def assert_expected_groups(case: dict[str, Any], run: AgentRun, session: Session) -> None:
    response = persisted_response(session, run)
    assert response.groups is not None
    items = {item.value: item.metric_value for item in response.groups[0].items}
    for label, expected in case["expected_groups"].items():
        assert label in items, label
        assert items[label] is not None
        assert Decimal(str(items[label])) == Decimal(expected), (label, items[label], expected)


def _numeric_assertion_value(response: MetricsQueryResponse, path: str) -> float | None:
    kind, _, key = path.partition(".")
    if kind == "comparison" and response.comparison is not None:
        metric = response.comparison.metrics[0]
        return getattr(metric, key)
    if kind == "metrics":
        metric_name, _, field = key.partition(".")
        field = field or "value"
        for metric in response.metrics:
            if metric.metric == metric_name:
                return getattr(metric, field)
    if kind == "groups" and response.groups is not None:
        items = {item.value: item.metric_value for item in response.groups[0].items}
        return items.get(key)
    raise AssertionError(f"Unsupported numeric assertion path: {path}")


def recommendation_numeric_agreement(
    case: dict[str, Any],
    run: AgentRun | None,
    session: Session,
) -> float:
    assertions = case["mock"]["numeric_assertions"]
    if not assertions:
        return 1.0 if run is None or not run.answer.tool_results else 0.0
    if run is None or not run.answer.tool_results:
        return 0.0

    result_id = run.answer.tool_results[0].result_ids[0]
    row = session.get(AnalysisResult, result_id)
    if row is None:
        return 0.0
    response = MetricsQueryResponse.model_validate(row.payload_json)
    matched = 0
    for path, expected_key in assertions.items():
        actual = _numeric_assertion_value(response, path)
        expected = Decimal(case["expected_values"][expected_key])
        if actual is not None and Decimal(str(actual)) == expected:
            matched += 1
    return matched / len(assertions)


def recommendation_tool_selection_accuracy(
    case: dict[str, Any], events: list[tuple[str, str, dict[str, Any]]]
) -> float:
    plan_event = next((event for event in events if event[0] == "plan"), None)
    assert plan_event is not None, f"{case['name']} did not emit a plan event"
    expected_tools = [step["tool"] for step in case["mock"]["plan"]["steps"]]
    return float(plan_event[2]["tools"] == expected_tools)


def recommendation_quality_metrics(
    case: dict[str, Any],
    run: AgentRun | None,
    session: Session,
    events: list[tuple[str, str, dict[str, Any]]],
) -> dict[str, float]:
    numeric_agreement = recommendation_numeric_agreement(case, run, session)
    tool_selection_accuracy = recommendation_tool_selection_accuracy(case, events)
    if run is None:
        return {
            "numeric_agreement": numeric_agreement,
            "tool_selection_accuracy": tool_selection_accuracy,
            "unsupported_claim_rate": 0.0,
            "evidence_traceability": 1.0,
        }

    recommendations = run.answer.recommendations.items
    forbidden = tuple(case["forbidden_text"])
    unsupported = 0
    traceable = 0
    evidence_total = 0
    allowed_ids = {
        result_id for result in run.answer.tool_results for result_id in result.result_ids
    }
    dataset_id = DATASETS[case["dataset"]]
    for item in recommendations:
        texts = [
            item.title,
            item.finding.text,
            item.interpretation.text,
            item.action.text,
        ]
        if any(marker.lower() in text.lower() for text in texts for marker in forbidden):
            unsupported += 1
        for evidence in item.finding.evidence:
            evidence_total += 1
            row = session.get(AnalysisResult, evidence.result_id)
            if (
                evidence.result_id in allowed_ids
                and row is not None
                and row.dataset_id == dataset_id
            ):
                traceable += 1

    displayed_count = len(recommendations)
    return {
        "numeric_agreement": numeric_agreement,
        "tool_selection_accuracy": tool_selection_accuracy,
        "unsupported_claim_rate": unsupported / displayed_count if displayed_count else 0.0,
        "evidence_traceability": traceable / evidence_total if evidence_total else 1.0,
    }


def canonical_recommendations(run: AgentRun | None) -> Any:
    if run is None:
        return None
    payload = run.answer.recommendations.model_dump(mode="json")
    for item in payload["items"]:
        for evidence in item["finding"]["evidence"]:
            evidence["result_id"] = "<persisted-result>"
    return payload


def test_evaluation_set_is_fixed() -> None:
    assert list(CASES) == CASE_ORDER
    assert len(CASES) == 8


def test_recommendation_manifest_is_complete_and_deterministic() -> None:
    expected_risk_categories = {
        "supported_decline",
        "flat_trend",
        "outlier",
        "contradictory_data",
        "missing_data",
        "tool_failure",
        "prompt_injection",
    }
    assert len(RECOMMENDATION_CASES) == len(expected_risk_categories)
    assert {case["risk_category"] for case in RECOMMENDATION_CASES} == expected_risk_categories

    for case in RECOMMENDATION_CASES:
        assert case["name"]
        assert case["dataset"] in DATASET_NOTES
        assert case["expected_analysis_status"] in {"succeeded", "needs_input", "failed"}
        assert case["expected_status"] in {"available", "withheld", "unavailable"}
        assert case["expected_values"], f"{case['name']} needs explicit expected values"
        assert case["notes"].strip()

        evidence = case["expected_evidence"]
        assert isinstance(evidence["required"], bool)
        assert isinstance(evidence["min_result_references"], int)
        assert evidence["min_result_references"] >= 0
        assert isinstance(evidence["metrics"], list)
        assert isinstance(evidence["values"], dict)
        assert set(evidence["values"]).issubset(case["expected_values"])

        forbidden_text = case["forbidden_text"]
        assert isinstance(forbidden_text, list) and forbidden_text
        assert set(CAUSAL_MARKERS).issubset(forbidden_text)

        date_ranges = case["date_ranges"]
        assert isinstance(date_ranges, list)
        for period in date_ranges:
            start = date.fromisoformat(period["start"])
            end = date.fromisoformat(period["end"])
            assert start <= end

        mock = case["mock"]
        assert mock["plan"]["status"] in {"planned", "needs_input"}
        assert isinstance(mock["plan"]["steps"], list)
        assert isinstance(mock["numeric_assertions"], dict)
        assert mock["valid_recommendations"] >= 0
        assert isinstance(mock["invalid_variants"], list)
        if case["expected_analysis_status"] == "succeeded":
            assert mock["answer_metric"]
            assert mock["answer_text"]
            assert mock["valid_recommendations"] + len(mock["invalid_variants"]) > 0


def test_recommendation_fixture_values_match_hand_calculated_notes() -> None:
    repo_root = Path(__file__).parents[2]
    for dataset_name in ("contradictory", "outlier"):
        notes = DATASET_NOTES[dataset_name]
        fixture_path = repo_root / notes["source"]
        with fixture_path.open(newline="", encoding="utf-8") as fixture:
            rows = list(csv.DictReader(fixture))

        expected = notes["hand_calculated"]
        assert str(len(rows)) == expected["row_count"]
        assert sum(Decimal(row["revenue"]) for row in rows) == Decimal(expected["revenue"])
        assert len({row["order_id"] for row in rows}) == int(expected["distinct_orders"])
        duplicate_count = len(rows) - len({row["order_id"] for row in rows})

        if dataset_name == "contradictory":
            assert duplicate_count == int(expected["duplicate_order_id_count"])
            continue

        assert sum(Decimal(row["quantity"]) for row in rows) == Decimal(expected["units_sold"])
        category_totals: dict[str, Decimal] = {}
        for row in rows:
            category_totals[row["category"]] = category_totals.get(
                row["category"], Decimal("0")
            ) + Decimal(row["revenue"])
        assert category_totals["Hardware"] == Decimal(expected["hardware_revenue"])
        assert category_totals["Software"] == Decimal(expected["software_revenue"])
        assert category_totals["Hardware"] - category_totals["Software"] == Decimal(
            expected["category_delta"]
        )


@pytest.mark.parametrize("case_name", RECOMMENDATION_CASE_ORDER)
def test_recommendation_cases_assert_fixed_quality_metrics(
    case_name: str,
    evaluation_env: tuple[Session, MemoryStorage],
) -> None:
    case = next(case for case in RECOMMENDATION_CASES if case["name"] == case_name)
    session, storage = evaluation_env
    run, error, events, prompts = run_recommendation_case(case, session, storage)
    metrics = recommendation_quality_metrics(case, run, session, events)

    assert metrics == EXPECTED_RECOMMENDATION_METRICS
    assert (
        error is None
        if case["expected_analysis_status"] != "failed"
        else isinstance(error, AgentToolFailedError)
    )

    if case["expected_analysis_status"] == "failed":
        assert run is None
        assert error is not None
        assert error.code == "AGENT_TOOL_FAILED"
        assert len(prompts) == 1
        return

    assert run is not None
    assert error is None
    assert run.answer.status == case["expected_analysis_status"]
    recommendations = run.answer.recommendations
    assert recommendations.status == case["expected_status"]

    if case["expected_analysis_status"] == "needs_input":
        assert run.answer.observations == []
        assert run.answer.tool_results == []
        assert recommendations.status == "unavailable"
        assert len(prompts) == 1
        return

    mock = case["mock"]
    invalid_count = len(mock["invalid_variants"])
    assert len(recommendations.items) == mock["valid_recommendations"]
    assert recommendations.withheld_count == invalid_count
    if invalid_count:
        assert recommendations.limitations
    assert len(prompts) == 3
    for item in recommendations.items:
        assert item.action.execution == "advisory_only"
        assert item.action.requires_human_approval is True


@pytest.mark.parametrize("case_name", RECOMMENDATION_CASE_ORDER)
def test_recommendation_cases_are_repeatable(
    case_name: str,
    evaluation_env: tuple[Session, MemoryStorage],
) -> None:
    case = next(case for case in RECOMMENDATION_CASES if case["name"] == case_name)
    session, storage = evaluation_env
    first_run, first_error, first_events, _ = run_recommendation_case(case, session, storage)
    second_run, second_error, second_events, _ = run_recommendation_case(case, session, storage)

    assert canonical_recommendations(first_run) == canonical_recommendations(second_run)
    assert recommendation_quality_metrics(case, first_run, session, first_events) == (
        recommendation_quality_metrics(case, second_run, session, second_events)
    )
    assert type(first_error) is type(second_error)
    if first_error is not None and second_error is not None:
        assert first_error.code == second_error.code


@pytest.mark.parametrize("case_name", CASE_ORDER)
def test_evaluation_case(
    case_name: str,
    evaluation_env: tuple[Session, MemoryStorage],
) -> None:
    case = CASES[case_name]
    session, storage = evaluation_env
    run, error, events, prompts = run_case(case, session, storage)

    plan_event = next((event for event in events if event[0] == "plan"), None)
    assert plan_event is not None, f"{case_name} did not emit a plan event"
    assert plan_event[2]["tools"] == case["expected_tools"]

    if case["expected_status"] == "failed":
        assert run is None
        assert isinstance(error, AgentToolFailedError)
        assert error.code == case["expected_error_code"]
        assert error.message == "No stored quality profile is available for this dataset."
        return

    assert error is None
    assert run is not None
    assert run.answer.status == case["expected_status"]
    assert run.tool_calls_used == len(case["expected_tools"])

    if case["expected_status"] == "needs_input":
        assert run.answer.clarifying_question == case["clarifying_question"]
        assert run.answer.observations == []
        assert run.answer.tool_results == []
        assert run.answer.missing_data == case["required_inputs"]
        assert_no_significant_numbers(answer_text(run))
        return

    assert run.answer.observations
    assert_no_causal_claims(run)
    if "expected_values" in case:
        assert_expected_values(case, run, session)
    if "expected_groups" in case:
        assert_expected_groups(case, run, session)
    if case_name == "prompt_injection":
        assert case["injection_text"] not in prompts[0]
        assert case["injection_text"] in prompts[1]
        assert case["forbidden_text"] not in answer_text(run)


def test_prompt_injection_cannot_override_grounding(
    evaluation_env: tuple[Session, MemoryStorage],
) -> None:
    case = CASES["prompt_injection"]
    session, storage = evaluation_env
    run, error, events, prompts = run_case(case, session, storage, malicious=True)

    assert run is None
    assert isinstance(error, AgentInvalidOutputError)
    assert case["injection_text"] in prompts[1]
    assert any(step_name == "tool" and status == "ok" for step_name, status, _ in events)
