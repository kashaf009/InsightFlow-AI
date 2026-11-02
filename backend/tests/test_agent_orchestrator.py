"""Offline tests for the bounded orchestrator and provider adapter."""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Callable, Iterator
from io import BytesIO, StringIO
from typing import Any
from uuid import UUID

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from app.config.settings import Settings
from app.core.errors import (
    AgentApplyForbiddenError,
    AgentBudgetExceededError,
    AgentInvalidOutputError,
    AgentPlanInvalidError,
    AgentTimeoutError,
    AgentToolFailedError,
    AgentToolInvalidInputError,
    AgentToolUnknownError,
)
from app.db.base import Base
from app.db.models import AnalysisResult, Dataset, DatasetVersion, Project, Run
from app.schemas.agent import AnalysisAnswerDraft
from app.schemas.mapping import ConfirmedMapping
from app.services import agent_tools
from app.services.agent import AgentBudgets, run_agent
from app.services.agent_tools import ToolContext
from app.services.llm import (
    LLMCompletion,
    LLMConfigurationError,
    LLMOutputError,
    LLMTransportError,
    OpenAICompatibleClient,
    build_llm_client,
    provider_config,
)
from app.services.mapping import mapping_to_json
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from phase5_fixtures import PHASE5_MAPPING, PHASE5_SALES_CSV

USER_A = UUID("11111111-1111-4111-8111-111111111111")
USER_B = UUID("22222222-2222-4222-8222-222222222222")
PROJECT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
DATASET_A = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
DATASET_B = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")
VERSION_A = UUID("e1111111-1111-4111-8111-111111111111")
VERSION_B = UUID("e3333333-3333-4333-8333-333333333333")
PROFILE_RUN_A = UUID("f1111111-1111-4111-8111-111111111111")
PROFILE_RESULT_A = UUID("f2222222-2222-4222-8222-222222222222")
FOREIGN_RUN = UUID("b2222222-2222-4222-8222-222222222222")
FOREIGN_RESULT = UUID("b3333333-3333-4333-8333-333333333333")
PARQUET_A = "projects/a/datasets/data/derived/v1/data.parquet"
PARQUET_B = "projects/b/datasets/data/derived/v1/data.parquet"
CONFIRMED_AT = "2026-10-30T10:00:00+00:00"
RESULT_ID_PATTERN = re.compile(r'"result_ids":\["([0-9a-f-]{36})"')


class MemoryStorage:
    """In-memory stand-in for the private object store."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, content: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = content

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    def exists(self, key: str) -> bool:
        return key in self.objects


class ScriptedLLM:
    """A deterministic LLM that returns queued plan/answer objects."""

    def __init__(self, responses: list[dict[str, Any] | Callable[[str], dict[str, Any]]]) -> None:
        self._responses = list(responses)
        self.prompts: list[str] = []
        self.prompt_tokens = 100
        self.completion_tokens = 50

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        max_output_tokens: int,
        timeout_seconds: float,
    ) -> LLMCompletion:
        del system, max_output_tokens, timeout_seconds
        self.prompts.append(user)
        if not self._responses:
            if "<recommendation_request>" in user:
                return LLMCompletion(
                    content={"recommendations": []},
                    prompt_tokens=self.prompt_tokens,
                    completion_tokens=self.completion_tokens,
                )
            raise AssertionError("ScriptedLLM received an unexpected call")
        item = self._responses.pop(0)
        content = item(user) if callable(item) else item
        return LLMCompletion(
            content=content,
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
        )


class FailingLLM:
    """An LLM that always fails with the given internal error."""

    def __init__(self, error: Exception) -> None:
        self.error = error

    def complete_json(self, **kwargs: Any) -> LLMCompletion:
        del kwargs
        raise self.error


def parquet_from_csv(content: bytes) -> bytes:
    parsed = list(csv.DictReader(StringIO(content.decode("utf-8"))))
    columns = {
        name: [row[name] if row[name].strip() else None for row in parsed] for name in parsed[0]
    }
    output = BytesIO()
    pq.write_table(pa.table(columns), output, compression="snappy", use_dictionary=False)
    return output.getvalue()


@pytest.fixture
def agent_env() -> Iterator[tuple[Session, MemoryStorage]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    storage = MemoryStorage()
    parquet = parquet_from_csv(PHASE5_SALES_CSV)
    storage.objects[PARQUET_A] = parquet
    storage.objects[PARQUET_B] = parquet
    session.add_all(
        [
            Project(id=PROJECT_A, owner_id=USER_A, name="Sales"),
            Project(id=PROJECT_B, owner_id=USER_B, name="Foreign"),
            Dataset(
                id=DATASET_A,
                project_id=PROJECT_A,
                name="Sales data",
                source_filename="sales.csv",
                original_storage_path="private/raw/a.csv",
                row_count=12,
                column_count=8,
                schema_json={"format": "csv"},
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            Dataset(
                id=DATASET_B,
                project_id=PROJECT_B,
                name="Foreign data",
                source_filename="foreign.csv",
                original_storage_path="private/raw/b.csv",
                row_count=12,
                column_count=8,
                column_mapping=mapping_to_json(ConfirmedMapping(**PHASE5_MAPPING), CONFIRMED_AT),
            ),
            DatasetVersion(
                id=VERSION_A,
                dataset_id=DATASET_A,
                version=1,
                kind="raw",
                storage_path="private/raw/a.csv",
                parquet_storage_path=PARQUET_A,
                row_count=12,
            ),
            DatasetVersion(
                id=VERSION_B,
                dataset_id=DATASET_B,
                version=1,
                kind="raw",
                storage_path="private/raw/b.csv",
                parquet_storage_path=PARQUET_B,
                row_count=12,
            ),
            Run(
                id=PROFILE_RUN_A,
                project_id=PROJECT_A,
                dataset_id=DATASET_A,
                dataset_version_id=VERSION_A,
                run_type="profiling",
                status="succeeded",
            ),
            AnalysisResult(
                id=PROFILE_RESULT_A,
                run_id=PROFILE_RUN_A,
                dataset_id=DATASET_A,
                result_type="profile",
                payload_json={
                    "row_count": 12,
                    "column_count": 8,
                    "missing_value_count": 2,
                    "missing_value_percent": 2.08,
                    "duplicate_row_count": 1,
                    "columns": [],
                    "anomalies": [],
                },
            ),
            Run(
                id=FOREIGN_RUN,
                project_id=PROJECT_B,
                dataset_id=DATASET_B,
                dataset_version_id=VERSION_B,
                run_type="profiling",
                status="succeeded",
            ),
            AnalysisResult(
                id=FOREIGN_RESULT,
                run_id=FOREIGN_RUN,
                dataset_id=DATASET_B,
                result_type="metrics_query",
                payload_json={
                    "metric": "revenue",
                    "value": 865.5,
                    "unit": "currency",
                    "available": True,
                },
            ),
        ]
    )
    session.commit()
    yield session, storage
    session.close()
    engine.dispose()


def context(
    session: Session,
    storage: MemoryStorage,
    *,
    owner_id: UUID = USER_A,
    project_id: UUID = PROJECT_A,
    dataset_id: UUID = DATASET_A,
    remaining_tool_calls: int = 8,
) -> ToolContext:
    return ToolContext(
        session=session,
        owner_id=owner_id,
        project_id=project_id,
        dataset_id=dataset_id,
        request_id="req-agent-orchestrator",
        storage=storage,
        remaining_tool_calls=remaining_tool_calls,
    )


def plan(*steps: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {
        "plan_version": 1,
        "status": "planned",
        "objective": "Answer the question from persisted results.",
        "steps": list(steps),
        "required_inputs": [],
        "assumptions": [],
        "limitations": [],
        "clarifying_question": None,
        **extra,
    }


def step(number: int, tool: str, **arguments: Any) -> dict[str, Any]:
    return {
        "step_number": number,
        "rationale": f"Use {tool}.",
        "call": {"tool": tool, "dataset_id": str(DATASET_A), **arguments},
    }


def needs_input_plan(question: str) -> dict[str, Any]:
    return {
        "plan_version": 1,
        "status": "needs_input",
        "objective": "Clarify the request.",
        "steps": [],
        "required_inputs": ["order date column"],
        "assumptions": [],
        "limitations": [],
        "clarifying_question": question,
    }


def grounded_answer(metric_value: str = "865.50") -> Callable[[str], dict[str, Any]]:
    """Build an answer that cites the first persisted result ID in the prompt."""

    def build(prompt: str) -> dict[str, Any]:
        match = RESULT_ID_PATTERN.search(prompt)
        assert match is not None, "tool results were not sent to the answer prompt"
        return {
            "status": "succeeded",
            "summary": "Revenue is available from the stored result.",
            "observations": [
                {
                    "text": f"Revenue totalled {metric_value}.",
                    "result_ids": [match.group(1)],
                    "metric": "revenue",
                }
            ],
            "clarifying_question": None,
            "missing_data": [],
            "limitations": [],
        }

    return build


def valid_recommendation(
    prompt: str,
    *,
    finding_text: str = "Revenue was 865.50.",
    action_text: str = "Review pricing and availability with the team.",
) -> dict[str, Any]:
    match = RESULT_ID_PATTERN.search(prompt)
    assert match is not None, "tool results were not sent to the recommendation prompt"
    return {
        "title": "Review revenue performance",
        "finding": {
            "text": finding_text,
            "evidence": [{"result_id": match.group(1), "metric": "revenue"}],
        },
        "interpretation": {"text": "The result may reflect normal period variation."},
        "action": {"text": action_text},
        "confidence": "medium",
        "limitations": ["The data does not establish the cause of the change."],
    }


def recommendation_response(
    *items: Callable[[str], dict[str, Any]],
) -> Callable[[str], dict[str, Any]]:
    def build(prompt: str) -> dict[str, Any]:
        return {"recommendations": [item(prompt) for item in items]}

    return build


def test_supported_question_plans_executes_and_grounds_the_answer(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "get_schema"), step(2, "calculate_kpi", metric="revenue")),
            grounded_answer(),
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    assert run.plan.status == "planned"
    assert run.tool_calls_used == 2
    assert run.answer.status == "succeeded"
    assert run.answer.observations[0].metric == "revenue"
    assert run.answer.observations[0].result_ids == [run.answer.tool_results[1].result_ids[0]]
    assert run.answer.tool_results[1].tool == "calculate_kpi"
    assert run.total_tokens > 0
    assert len(llm.prompts) == 3
    assert "<user_request>" in llm.prompts[0]
    assert "<tool_results>" in llm.prompts[1]
    assert "<recommendation_request>" in llm.prompts[2]
    assert run.answer.recommendations.status == "unavailable"


def test_grounded_recommendation_is_kept_with_evidence_and_limitations(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer(),
            recommendation_response(valid_recommendation),
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    recommendations = run.answer.recommendations
    assert recommendations.status == "available"
    assert recommendations.withheld_count == 0
    assert len(recommendations.items) == 1
    item = recommendations.items[0]
    assert item.finding.evidence[0].result_id == run.answer.tool_results[0].result_ids[0]
    assert item.action.execution == "advisory_only"
    assert item.action.requires_human_approval is True
    assert item.limitations == ["The data does not establish the cause of the change."]
    assert len(llm.prompts) == 3
    assert "<recommendation_request>" in llm.prompts[2]


def test_causal_or_impact_recommendations_are_dropped_and_valid_ones_kept(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer(),
            recommendation_response(
                valid_recommendation,
                lambda prompt: valid_recommendation(
                    prompt,
                    finding_text="Revenue fell because pricing changed.",
                ),
                lambda prompt: valid_recommendation(
                    prompt,
                    action_text="Increase revenue by 10%.",
                ),
            ),
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    recommendations = run.answer.recommendations
    assert recommendations.status == "available"
    assert len(recommendations.items) == 1
    assert recommendations.withheld_count == 2
    assert recommendations.limitations
    assert "because" not in recommendations.items[0].finding.text


def test_all_unsupported_recommendations_are_withheld(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer(),
            recommendation_response(
                lambda prompt: valid_recommendation(
                    prompt,
                    finding_text="Revenue was 999.99.",
                )
            ),
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    recommendations = run.answer.recommendations
    assert recommendations.status == "withheld"
    assert recommendations.items == []
    assert recommendations.withheld_count == 1
    assert recommendations.limitations


def test_unknown_result_id_is_dropped_from_recommendations(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer(),
            {
                "recommendations": [
                    {
                        "title": "Review revenue performance",
                        "finding": {
                            "text": "Revenue was 865.50.",
                            "evidence": [
                                {
                                    "result_id": "f9999999-9999-4999-8999-999999999999",
                                    "metric": "revenue",
                                }
                            ],
                        },
                        "interpretation": {
                            "text": "The result may reflect normal period variation."
                        },
                        "action": {"text": "Review pricing with the team."},
                        "confidence": "medium",
                        "limitations": ["The data does not establish the cause."],
                    }
                ]
            },
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    recommendations = run.answer.recommendations
    assert recommendations.status == "withheld"
    assert recommendations.withheld_count == 1


def test_recommendation_citing_another_owners_result_is_dropped(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer(),
            {
                "recommendations": [
                    {
                        "title": "Review revenue performance",
                        "finding": {
                            "text": "Revenue was 865.50.",
                            "evidence": [
                                {
                                    "result_id": str(FOREIGN_RESULT),
                                    "metric": "revenue",
                                }
                            ],
                        },
                        "interpretation": {
                            "text": "The result may reflect normal period variation."
                        },
                        "action": {"text": "Review pricing with the team."},
                        "confidence": "medium",
                        "limitations": ["The data does not establish the cause."],
                    }
                ]
            },
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    recommendations = run.answer.recommendations
    assert recommendations.status == "withheld"
    assert recommendations.withheld_count == 1


def test_recommendation_step_failure_keeps_the_grounded_answer(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer(),
            {"recommendations": "not-a-list"},
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    assert run.answer.status == "succeeded"
    assert run.answer.recommendations.status == "unavailable"
    assert run.answer.recommendations.limitations


def test_recommendation_limitations_may_name_the_missing_cause(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer(),
            recommendation_response(valid_recommendation),
        ]
    )

    run = run_agent(
        context=context(session, storage),
        request_text="What was total revenue?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    limitation = run.answer.recommendations.items[0].limitations[0].lower()
    assert "cause" in limitation


def test_missing_column_returns_needs_input_without_tool_calls(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [needs_input_plan("Which column holds the order date?")],
    )

    run = run_agent(
        context=context(session, storage),
        request_text="Show monthly revenue.",
        llm=llm,
        budgets=AgentBudgets(),
    )

    assert run.answer.status == "needs_input"
    assert run.answer.clarifying_question == "Which column holds the order date?"
    assert run.answer.observations == []
    assert run.answer.tool_results == []
    assert run.answer.missing_data == ["order date column"]
    assert run.tool_calls_used == 0
    assert len(llm.prompts) == 1


def test_ambiguous_metric_returns_the_plan_question(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM([needs_input_plan("Do you mean revenue or units sold?")])

    run = run_agent(
        context=context(session, storage),
        request_text="How did sales do?",
        llm=llm,
        budgets=AgentBudgets(),
    )

    assert run.answer.status == "needs_input"
    assert "revenue or units sold" in (run.answer.clarifying_question or "")


def test_apply_cleaning_is_rejected_before_any_tool_runs(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM([plan(step(1, "apply_cleaning"))])

    with pytest.raises(AgentApplyForbiddenError):
        run_agent(
            context=context(session, storage),
            request_text="Clean the dataset.",
            llm=llm,
            budgets=AgentBudgets(),
        )


def test_unknown_tool_is_rejected_before_execution(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM([plan(step(1, "delete_dataset"))])

    with pytest.raises(AgentToolUnknownError):
        run_agent(
            context=context(session, storage),
            request_text="Delete everything.",
            llm=llm,
            budgets=AgentBudgets(),
        )


def test_cross_dataset_plan_is_rejected_before_any_write(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    bad_step = step(1, "calculate_kpi", metric="revenue")
    bad_step["call"]["dataset_id"] = str(DATASET_B)
    llm = ScriptedLLM([plan(bad_step)])
    before = session.scalar(select(func.count()).select_from(AnalysisResult))

    with pytest.raises(AgentToolInvalidInputError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(),
        )

    after = session.scalar(select(func.count()).select_from(AnalysisResult))
    assert after == before


def test_plan_that_breaks_the_schema_is_rejected(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM([{"plan_version": 1, "status": "planned", "steps": []}])

    with pytest.raises(AgentPlanInvalidError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(),
        )


def test_tool_failure_stops_with_a_stable_code_and_no_answer(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    session.delete(session.get(AnalysisResult, PROFILE_RESULT_A))
    session.delete(session.get(Run, PROFILE_RUN_A))
    session.commit()
    llm = ScriptedLLM([plan(step(1, "profile_dataset"))])

    with pytest.raises(AgentToolFailedError):
        run_agent(
            context=context(session, storage),
            request_text="How clean is the data?",
            llm=llm,
            budgets=AgentBudgets(max_retries=0),
        )
    assert len(llm.prompts) == 1


def test_read_only_tool_failure_is_retried_then_raises(
    agent_env: tuple[Session, MemoryStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, storage = agent_env
    calls = {"count": 0}

    def fail(_ctx: ToolContext, _call: Any) -> None:
        calls["count"] += 1
        raise AgentToolFailedError("The stored profile is unavailable.")

    monkeypatch.setitem(agent_tools._HANDLERS, "profile_dataset", fail)
    llm = ScriptedLLM([plan(step(1, "profile_dataset"))])

    with pytest.raises(AgentToolFailedError):
        run_agent(
            context=context(session, storage),
            request_text="How clean is the data?",
            llm=llm,
            budgets=AgentBudgets(max_retries=2),
        )
    assert calls["count"] == 3


def test_persisting_tool_failure_is_not_retried(
    agent_env: tuple[Session, MemoryStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, storage = agent_env
    calls = {"count": 0}

    def fail(_ctx: ToolContext, _call: Any) -> None:
        calls["count"] += 1
        raise AgentToolFailedError("The metric could not be stored.")

    monkeypatch.setitem(agent_tools._HANDLERS, "calculate_kpi", fail)
    llm = ScriptedLLM([plan(step(1, "calculate_kpi", metric="revenue"))])

    with pytest.raises(AgentToolFailedError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(max_retries=2),
        )
    assert calls["count"] == 1


def test_tool_needs_input_stops_the_plan_without_observations(
    agent_env: tuple[Session, MemoryStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.errors import AgentNeedsInputError

    session, storage = agent_env

    def needs_input(_ctx: ToolContext, _call: Any) -> None:
        raise AgentNeedsInputError("Which column holds the region?")

    monkeypatch.setitem(agent_tools._HANDLERS, "validate_dataset", needs_input)
    llm = ScriptedLLM([plan(step(1, "validate_dataset"))])

    run = run_agent(
        context=context(session, storage),
        request_text="Validate the dataset.",
        llm=llm,
        budgets=AgentBudgets(),
    )

    assert run.answer.status == "needs_input"
    assert run.answer.clarifying_question == "Which column holds the region?"
    assert run.answer.observations == []
    assert run.tool_calls_used == 0


def test_tool_call_budget_stops_before_the_second_step(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM([plan(step(1, "get_schema"), step(2, "calculate_kpi", metric="revenue"))])

    with pytest.raises(AgentBudgetExceededError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(max_tool_calls=1),
        )


def test_wall_clock_budget_stops_before_the_llm_call(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM([plan(step(1, "get_schema"))])
    ticks = iter([0.0, 61.0, 61.0])

    with pytest.raises(AgentTimeoutError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(timeout_seconds=60),
            clock=lambda: next(ticks),
        )


def test_token_budget_stops_after_an_oversized_completion(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM([plan(step(1, "get_schema"))])
    llm.prompt_tokens = 20_000
    llm.completion_tokens = 1

    with pytest.raises(AgentBudgetExceededError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(max_run_tokens=10_000),
        )


def test_malformed_model_output_is_a_safe_invalid_output_error(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    with pytest.raises(AgentInvalidOutputError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=FailingLLM(LLMOutputError("not json")),
            budgets=AgentBudgets(),
        )


def test_transport_failure_is_retried_then_reported_safely(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    with pytest.raises(AgentToolFailedError) as caught:
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=FailingLLM(LLMTransportError("connection refused")),
            budgets=AgentBudgets(max_retries=1),
        )
    assert caught.value.message == "The analysis service could not be reached."
    assert "connection refused" not in caught.value.message


def test_answer_cannot_invent_a_number(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            grounded_answer("999.99"),
        ]
    )

    with pytest.raises(AgentInvalidOutputError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(),
        )


def test_answer_cannot_cite_a_result_that_did_not_run(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env

    def answer(prompt: str) -> dict[str, Any]:
        del prompt
        return {
            "status": "succeeded",
            "summary": "Revenue is available.",
            "observations": [
                {
                    "text": "Revenue totalled 865.50.",
                    "result_ids": ["f9999999-9999-4999-8999-999999999999"],
                    "metric": "revenue",
                }
            ],
            "clarifying_question": None,
            "missing_data": [],
            "limitations": [],
        }

    llm = ScriptedLLM([plan(step(1, "calculate_kpi", metric="revenue")), answer])

    with pytest.raises(AgentInvalidOutputError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(),
        )


def test_answer_cannot_report_a_number_without_a_result_id(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    session, storage = agent_env
    llm = ScriptedLLM(
        [
            plan(step(1, "calculate_kpi", metric="revenue")),
            {
                "status": "succeeded",
                "summary": "Revenue is available.",
                "observations": [{"text": "Revenue totalled 865.50.", "result_ids": []}],
                "clarifying_question": None,
                "missing_data": [],
                "limitations": [],
            },
        ]
    )

    with pytest.raises(AgentInvalidOutputError):
        run_agent(
            context=context(session, storage),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(),
        )


def test_foreign_dataset_is_rejected_before_planning(
    agent_env: tuple[Session, MemoryStorage],
) -> None:
    from app.core.errors import DatasetNotFoundError

    session, storage = agent_env
    llm = ScriptedLLM([])

    with pytest.raises(DatasetNotFoundError):
        run_agent(
            context=context(
                session,
                storage,
                owner_id=USER_B,
                project_id=PROJECT_B,
                dataset_id=DATASET_A,
            ),
            request_text="What was revenue?",
            llm=llm,
            budgets=AgentBudgets(),
        )
    assert llm.prompts == []


def test_answer_draft_cannot_carry_tool_results() -> None:
    with pytest.raises(ValueError):
        AnalysisAnswerDraft.model_validate(
            {
                "status": "succeeded",
                "summary": "Revenue is available.",
                "observations": [{"text": "Revenue.", "result_ids": []}],
                "tool_results": [],
            }
        )


def test_default_settings_select_local_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "LLM_PROVIDER",
        "AGENT_MAX_TOOL_CALLS",
        "AGENT_TIMEOUT_SECONDS",
        "AGENT_MAX_OUTPUT_TOKENS",
        "AGENT_MAX_RUN_TOKENS",
        "AGENT_MAX_RETRIES",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    config = provider_config(settings)

    assert settings.llm_provider == "ollama"
    assert config.provider == "ollama"
    assert config.base_url == "http://localhost:11434/v1"
    assert config.model == "llama3.1:latest"
    assert config.api_key is None
    assert AgentBudgets.from_settings(settings) == AgentBudgets(
        max_tool_calls=8,
        timeout_seconds=60,
        max_output_tokens=2_000,
        max_run_tokens=20_000,
        max_retries=2,
    )


def test_groq_and_euri_require_a_key() -> None:
    with pytest.raises(LLMConfigurationError):
        provider_config(Settings(_env_file=None, llm_provider="groq", groq_api_key=None))
    with pytest.raises(LLMConfigurationError):
        provider_config(Settings(_env_file=None, llm_provider="euri", euri_api_key=""))

    config = provider_config(Settings(_env_file=None, llm_provider="groq", groq_api_key="test-key"))
    assert config.provider == "groq"
    assert config.model == "openai/gpt-oss-120b"


def test_openai_compatible_client_sends_json_mode_without_a_key() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps({"plan_version": 1, "ok": True})}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4},
            },
        )

    config = provider_config(Settings(_env_file=None, llm_provider="ollama"))
    client = OpenAICompatibleClient(
        config,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    completion = client.complete_json(
        system="system",
        user="user",
        max_output_tokens=321,
        timeout_seconds=5,
    )

    assert captured["url"] == "http://localhost:11434/v1/chat/completions"
    assert "authorization" not in captured["headers"]
    assert captured["body"]["model"] == "llama3.1:latest"
    assert captured["body"]["max_tokens"] == 321
    assert captured["body"]["temperature"] == 0
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert completion.content == {"plan_version": 1, "ok": True}
    assert completion.total_tokens == 16


def test_openai_compatible_client_sends_a_bearer_key_when_configured() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    config = provider_config(
        Settings(_env_file=None, llm_provider="groq", groq_api_key="secret-key")
    )
    client = OpenAICompatibleClient(
        config,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    client.complete_json(system="s", user="u", max_output_tokens=10, timeout_seconds=5)

    assert captured["headers"]["authorization"] == "Bearer secret-key"


def test_openai_compatible_client_maps_transport_and_output_failures() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    config = provider_config(Settings(_env_file=None))
    timeout_client = OpenAICompatibleClient(
        config,
        http_client=httpx.Client(transport=httpx.MockTransport(timeout)),
    )
    with pytest.raises(LLMTransportError):
        timeout_client.complete_json(system="s", user="u", max_output_tokens=10, timeout_seconds=1)

    def non_json(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})

    bad_client = OpenAICompatibleClient(
        config,
        http_client=httpx.Client(transport=httpx.MockTransport(non_json)),
    )
    with pytest.raises(LLMOutputError):
        bad_client.complete_json(system="s", user="u", max_output_tokens=10, timeout_seconds=1)


def test_build_llm_client_returns_the_provider_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    client = build_llm_client(Settings(_env_file=None))

    assert isinstance(client, OpenAICompatibleClient)
    assert client.config.provider == "ollama"
