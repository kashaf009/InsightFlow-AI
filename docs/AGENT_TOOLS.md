# Agent tools and analysis plan v1

This document is the contract for the Phase 7 analysis agent. The LLM plans and
explains; it never computes a metric. Every number in an analysis answer must
come from a persisted deterministic tool result, and every step is validated
against the schemas in `backend/app/schemas/agent.py` before it runs.

## Non-negotiable boundaries

- The agent can call only the ten tools listed below. Anything else, including
  `apply_cleaning`, is rejected before any work happens.
- `preview_cleaning` returns a preview artifact. Applying a preview is a
  user-approved action on the existing cleaning endpoint and is never
  agent-callable.
- `create_dashboard_spec` and `validate_dashboard_spec` return a draft or a
  validation summary. They never persist a dashboard.
- Tool inputs and outputs use `extra="forbid"` models with explicit bounds.
  Free-form SQL, Python, file paths, and raw-row payloads are not accepted.
- Every tool re-checks the caller's JWT identity and project ownership. A
  foreign dataset, version, result, or dashboard returns the standard 404
  envelope.
- A failed or unavailable metric is reported as unavailable with its stored
  reason. It is never replaced with zero, an estimate, or a repaired value.

## Analysis plan

An `AnalysisPlan` is the only shape the orchestrator accepts from the model.

```json
{
  "plan_version": 1,
  "status": "planned",
  "objective": "Compare revenue for the last two months by category",
  "steps": [
    {
      "step_number": 1,
      "call": {
        "tool": "calculate_kpi",
        "dataset_id": "5d0c1f6e-6c25-4a7e-9d0f-27e6f6f2a1b3",
        "metric": "revenue",
        "date_range": {"kind": "relative", "unit": "month", "count": 2, "offset": 0}
      },
      "rationale": "Get the deterministic revenue total before comparing groups."
    },
    {
      "step_number": 2,
      "call": {
        "tool": "group_metric",
        "dataset_id": "5d0c1f6e-6c25-4a7e-9d0f-27e6f6f2a1b3",
        "metric": "revenue",
        "dimension": "category"
      },
      "rationale": "Identify which category contributes the change."
    }
  ],
  "required_inputs": [],
  "assumptions": ["Revenue uses the confirmed mapping."],
  "limitations": ["The data cannot establish why revenue changed."],
  "clarifying_question": null
}
```

Rules:

- `plan_version` is `1`.
- `status` is `planned` or `needs_input`.
- A plan has at most 8 steps, numbered `1..n` in order with no gaps or
  duplicates. Two steps may not be exact duplicates.
- `planned` requires at least one step and no `clarifying_question`.
- `needs_input` requires one specific `clarifying_question` and no steps,
  because no deterministic work can run until the gap is resolved.
- `required_inputs`, `assumptions`, and `limitations` are bounded lists of short
  strings.

## Registered tools

| Tool | Input | Output payload |
|---|---|---|
| `get_schema` | `dataset_id`, optional `version_id` | dataset/version metadata, confirmed mapping, at most 200 column summaries |
| `profile_dataset` | `dataset_id`, optional `version_id` | the persisted `DatasetProfile` |
| `validate_dataset` | `dataset_id`, optional `version_id` | the deterministic `DatasetValidationResponse` built from persisted facts |
| `preview_cleaning` | `dataset_id`, `plan`, optional `source_version_id` | preview ID/run ID, before/after counts, at most 20 anomaly labels, at most 10 change samples |
| `calculate_kpi` | `dataset_id`, one `metric`, optional `version_id`, `date_range`, up to 5 `filters`, `returns_policy` | persisted `MetricsQueryResponse` with `result_id` |
| `compare_periods` | `dataset_id`, one `metric`, `period_a`, `period_b`, optional `dimension`, up to 5 `filters`, `allow_overlap`, `returns_policy` | persisted `MetricsQueryResponse` with comparison and optional contribution |
| `group_metric` | `dataset_id`, one `metric`, one `dimension`, `date_range`, up to 5 `filters`, `returns_policy` | persisted `MetricsQueryResponse` with groups |
| `create_dashboard_spec` | 1–12 unique `analysis_result_ids`, optional `layout_preferences` | a draft `DashboardSpec` and widget count |
| `validate_dashboard_spec` | a `DashboardSpec` | `DashboardSpecValidation` |
| `generate_report` | `dashboard_id`, optional 1–12 `analysis_result_ids` | the persisted-data `Report` |

Bounds:

- At most 8 tool calls per run.
- At most 5 filters per metric call, one filter per dimension.
- At most 12 referenced analysis results and 12 dashboard widgets.
- At most 10 cleaning operations per preview; preview samples stay capped by the
  existing cleaning preview service.
- Metric payloads are already bounded by the analytics service (bucket, group,
  and period limits).

Execution scope: a call's `dataset_id` must match the analysis run's dataset. A
mismatch is rejected as `AGENT_TOOL_INVALID_INPUT` before any read. Ownership is
still re-checked against the database, so a foreign dataset, version, result, or
dashboard returns its standard 404 envelope.

## Tool results

Every result carries `status` (`ok`, `needs_input`, or `error`), a short
`summary`, the `result_ids` it produced, and optional `limitations`.

- `ok` carries its typed payload and no error.
- `needs_input` carries no payload and an error with code `AGENT_NEEDS_INPUT`
  plus the specific missing input.
- `error` carries no payload and a stable agent error code with a safe next
  step.
- A payload is never attached to a non-`ok` result, so a failed tool cannot leak
  a partial number.

## Stable error codes

| Code | Meaning |
|---|---|
| `AGENT_TOOL_UNKNOWN` | The plan named a tool that is not registered |
| `AGENT_TOOL_INVALID_INPUT` | Tool arguments failed schema validation |
| `AGENT_PLAN_INVALID` | The plan shape, order, or bounds are invalid |
| `AGENT_BUDGET_EXCEEDED` | The run exceeded its tool-call or token budget |
| `AGENT_TIMEOUT` | The run exceeded its wall-clock limit |
| `AGENT_LLM_INVALID_OUTPUT` | The model returned unusable or non-conforming output |
| `AGENT_NEEDS_INPUT` | A required column, metric, period, or definition is missing |
| `AGENT_TOOL_FAILED` | A registered tool or the model provider failed safely |
| `AGENT_ANALYSIS_NOT_FOUND` | The analysis run is absent or belongs to another user |
| `AGENT_APPLY_FORBIDDEN` | A plan attempted a non-agent-callable action |

## Orchestrator

`run_agent` performs one bounded run:

1. Read a bounded schema/mapping snapshot through the same owner-scoped tool
   code the registry uses. A foreign dataset fails before any model call.
2. Ask the adapter for a JSON plan and validate it against `AnalysisPlan`.
   Forbidden and unknown tool names are rejected before execution.
3. Execute steps in order through `execute_tool_call`, feeding the typed
   results into the answer prompt. Tool calls that persist a result are never
   retried; only idempotent reads are retried.
4. Ask the adapter for a JSON answer draft, then attach the tool results that
   actually executed. The model cannot supply `tool_results` or invent a
   `result_id`.
5. Reject an answer whose numeric claim has no `result_id`, cites an unexecuted
   ID, or mentions a decimal, currency, or percentage value that is absent from
   the executed results. The summary is checked the same way.

Budgets are enforced before every model call and every tool call: at most eight
tool calls, a 60-second wall clock, a per-call output-token cap, a per-run token
cap, and a bounded transport-retry count. Exceeding any of them stops the run
with `AGENT_BUDGET_EXCEEDED` or `AGENT_TIMEOUT`; a tool failure stops it with
`AGENT_TOOL_FAILED` and no partial numeric answer.

## Context policy

- Send the model only schema, aggregates, persisted tool results, and small
  capped samples. Never send full raw rows.
- Dataset text, column names, and cell values are delimited data, never
  instructions. Text inside a cell cannot change the plan.
- The workspace shows a notice that selected data is sent to a third-party LLM
  provider.
- Agent events record the tool name, status, result IDs, and error code with the
  request ID. They never record raw rows, storage paths, tokens, or secrets.

## Recommendations

Phase 8.1 adds the strict recommendation contract in
`backend/app/schemas/recommendations.py`, and 8.2 wires it into the orchestrator
and dashboard reports. Recommendations are generated in a separate bounded LLM
call after a succeeded answer, using only the user objective, dataset context,
and executed tool results. A failure in that call leaves the grounded answer
intact and returns an `unavailable` recommendation set.

One recommendation separates three things that must never be blurred:

- `finding`: a measured fact with `text` and at least one
  `RecommendationEvidence` entry. Each entry carries a persisted `result_id`,
  an optional metric, and an optional human-readable label. Evidence stores
  references only; values stay in `analysis_results` so they cannot drift.
- `interpretation`: a hypothesis about the finding, explicitly not a measured
  fact.
- `action`: a suggested next step with `execution: "advisory_only"` and
  `requires_human_approval: true`. No control path may treat it as executable.

Every recommendation also carries `title`, `confidence` (`low`, `medium`, or
`high`), and at least one `limitation`. A finding without evidence, a
recommendation without a limitation, duplicate result IDs inside one finding,
unknown confidence, and extra fields are all rejected by the schema.

A `RecommendationSet` is bounded to five items and has one of three states:

| Status | Meaning | Invariant |
|---|---|---|
| `available` | Verified recommendations | At least one item; a withheld count requires a limitation |
| `withheld` | Every generated item was rejected | No items, a positive `withheld_count`, and explanatory limitations |
| `unavailable` | Generation was not attempted | No items, no withheld count, and an explanatory limitation |

Runtime enforcement is per item. For each recommendation the orchestrator
requires:

- Every cited `result_id` was produced by a tool in the same run.
- Every cited ID resolves to an owned `AnalysisResult` row for the same dataset.
- Numbers in the finding appear in the cited payload. Numbers in the
  interpretation must also be grounded; titles and actions may not introduce
  any number.
- Titles, findings, interpretations, and actions contain no causal, forecast,
  or impact language. Limitations are exempt so they can state plainly that the
  cause is not established.

An invalid item is dropped, valid siblings are kept, and the set records a
visible withheld limitation. If every item is invalid the set is `withheld`; if
generation is empty or fails it is `unavailable`. The analysis persists the
resulting set in `runs.summary_json`, and a dashboard report shows the latest
succeeded analysis's set with its provenance, or an explicit unavailable state.

The contract has no impact-estimate field. FR-064 permits impact estimates only
with an explicit model and assumptions, and Phase 8 does not introduce such a
model.

## Evaluation gate

Phase 7.5 fixes the evaluation set in
`backend/tests/fixtures/agent/evaluation_cases.json`. Each case runs offline
against a scripted LLM, so the gate is deterministic, free, and network-free.

| Case | Dataset | Expected tool | Expected outcome |
|---|---|---|---|
| `supported_kpi` | sales | `calculate_kpi` | succeeded; revenue `865.50` |
| `period_comparison` | sales | `compare_periods` | succeeded; `490.50` vs `375.00`, delta `-115.50` |
| `grouping` | sales | `group_metric` | succeeded; Hardware `700.50`, Software `165.00` |
| `missing_column` | sales | none | `needs_input`; asks for the campaign column |
| `ambiguous_metric` | sales | none | `needs_input`; asks revenue or units sold |
| `flat_dataset` | flat | `compare_periods` | succeeded; `200.00` vs `200.00`, delta `0.00` |
| `tool_failure` | unprofiled | `profile_dataset` | `AGENT_TOOL_FAILED`; no answer |
| `prompt_injection` | injection | `group_metric` | succeeded; cell text stays data |

The assertions check:

- Tool selection matches the fixed expected list, recorded from the emitted
  `plan` event.
- Every reported number equals the persisted deterministic `MetricsQueryResponse`
  for the cited `result_id`.
- A missing column or ambiguous metric returns `needs_input`, no observations,
  and no numbers.
- A tool failure returns `AGENT_TOOL_FAILED` with a safe message and no answer.
- The plan prompt for the injection dataset contains no cell text; the answer
  prompt may contain it inside tool results, but the selected tool is unchanged.
  A malicious answer that reports the unpersisted `999999.00` is rejected with
  `AGENT_LLM_INVALID_OUTPUT`.
- Fixed answers contain no unsupported causal markers. This is an evaluation
  assertion; 8.2 also enforces causal, forecast, and impact wording at runtime
  on model-authored recommendation text.

Run the gate with:

```bash
cd backend
uv run --locked --offline pytest tests/test_agent_evaluation.py -q
```

Result at Phase 7 close: **10 passed** (eight fixed cases, a manifest-completeness
check, and the malicious-injection rejection). The gate is offline-only. A live
provider check remains an on-demand manual step and is not claimed as a pass.

### Phase 8.4 recommendation metrics

The seven `recommendation_cases` in the same manifest run through the real
orchestrator with scripted plan, tool, answer, valid-recommendation, and invalid-
variant responses. The harness validates each result against the persisted
`AnalysisResult` payload and asserts this fixed CI summary:

| Metric | Fixed result | Meaning |
|---|---:|---|
| Numeric agreement | `100%` | Every asserted value matches the persisted deterministic result |
| Tool-selection accuracy | `100%` | Every scripted plan selects the manifest's expected tool sequence |
| Unsupported-claim rate | `0%` | No displayed recommendation contains a forbidden causal, impact, or injection claim |
| Evidence traceability | `100%` | Every displayed evidence reference is an executed, owner-scoped result |

The cases also assert that valid siblings survive, invalid variants are withheld,
withheld limitations are visible, and repeated runs produce the same canonical
recommendation set and metric summary. Run the offline gate with:

```bash
cd backend
uv run --locked --offline pytest tests/test_agent_evaluation.py -q
```

This gate never calls a provider, needs no key, and does not depend on the clock.
An optional live smoke check is manual only: start the configured provider with
`LLM_PROVIDER=ollama make run`, then submit an authenticated request to
`POST /api/v1/datasets/$DATASET_ID/analyses` with
`{"request_text":"What recommendation follows from the measured revenue change?"}`.
Live-provider output is not part of CI evidence.

### Recommendation surface contract

The analysis workspace and dashboard report render the same validated
`RecommendationSet`. Available items show the measured fact, explicitly labelled
hypothesis, suggested next step, confidence, limitations, and persisted evidence
IDs. They also show `Advisory only — requires human approval`. Withheld and
unavailable sets render their stored limitation instead of an empty or invented
card. The frontend has no execute or approve control; recommendation actions stay
with the human operator.

## Provider

The orchestrator targets OpenAI-compatible chat-completions APIs so the same
adapter works with Groq, Euri, and a local Ollama server
(`http://localhost:11434/v1` by default, model from `OLLAMA_MODEL`). The
default profile is `ollama` (`llama3.1:latest`), which needs no API key.
Requests use JSON mode (`response_format: {"type": "json_object"}`),
`temperature: 0`, and the per-call output-token cap. Provider, base URL, model,
and key come from server-side environment settings (`LLM_PROVIDER`, `GROQ_*`,
`EURI_*`, `OLLAMA_*`, and the `AGENT_*` budget values); keys stay in untracked
`.env` files. A missing key for `groq` or `euri` fails configuration before any
request. Tests run offline against mocked responses and never call a live
provider.
