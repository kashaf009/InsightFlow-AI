"""Fixed offline evaluation gate for the Phase 7 analysis agent.

The cases and expected values live in ``fixtures/agent/evaluation_cases.json``.
Each case runs against a scripted LLM so the gate is deterministic, free, and
network-free. The assertions check tool selection, persisted-number agreement,
``needs_input`` behaviour, safe tool failure, and prompt-injection resistance.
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

FLAT_DATASET = UUID("c1c1c1c1-c1c1-4c1c-8c1c-c1c1c1c1c1c1")
FLAT_VERSION = UUID("e2e2e2e2-e2e2-4e2e-8e2e-e2e2e2e2e2e2")
FAILURE_DATASET = UUID("c2c2c2c2-c2c2-4c2c-8c2c-c2c2c2c2c2c2")
FAILURE_VERSION = UUID("e4e4e4e4-e4e4-4e4e-8e4e-e4e4e4e4e4e4")
INJECTION_DATASET = UUID("c3c3c3c3-c3c3-4c3c-8c3c-c3c3c3c3c3c3")
INJECTION_VERSION = UUID("e5e5e5e5-e5e5-4e5e-8e5e-e5e5e5e5e5e5")

FLAT_PARQUET = "projects/a/datasets/flat/derived/v1/data.parquet"
FAILURE_PARQUET = "projects/a/datasets/failure/derived/v1/data.parquet"
INJECTION_PARQUET = "projects/a/datasets/injection/derived/v1/data.parquet"

DATASETS = {
    "sales": DATASET_A,
    "flat": FLAT_DATASET,
    "failure": FAILURE_DATASET,
    "injection": INJECTION_DATASET,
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


@pytest.fixture
def evaluation_env(request: pytest.FixtureRequest) -> tuple[Session, MemoryStorage]:
    """Add the flat, failure, and injection datasets to the shared agent env."""

    session, storage = request.getfixturevalue("agent_env")
    storage.objects[FLAT_PARQUET] = parquet_from_csv((EVAL_DIR / "flat_sales.csv").read_bytes())
    storage.objects[INJECTION_PARQUET] = parquet_from_csv(
        (EVAL_DIR / "injection_sales.csv").read_bytes()
    )
    storage.objects[FAILURE_PARQUET] = parquet_from_csv(PHASE5_SALES_CSV)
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
