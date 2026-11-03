import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Analysis } from "@/lib/api/analyses";
import type { DatasetSummary } from "@/lib/api/datasets";

import {
  AnalysisAnswerPanel,
  AnalysisComposer,
  AnalysisEmptyHint,
  AnalysisNotice,
  RecommendationSetPanel,
  AnalysisRunPanel,
} from "./AnalysisWorkspace";

const datasets: DatasetSummary[] = [
  {
    id: "dataset-1",
    project_id: "project-1",
    name: "Sales data",
    source_filename: "sales.csv",
    row_count: 12,
    column_count: 8,
    created_at: "2026-11-01T09:00:00Z",
    raw_version: {
      id: "version-1",
      version: 1,
      kind: "raw",
      row_count: 12,
      created_at: "2026-11-01T09:00:00Z",
      parquet_ready: true,
    },
  },
  {
    id: "dataset-2",
    project_id: "project-1",
    name: "Preparing data",
    source_filename: "preparing.csv",
    row_count: null,
    column_count: null,
    created_at: "2026-11-01T09:00:00Z",
    raw_version: {
      id: "version-2",
      version: 1,
      kind: "raw",
      row_count: null,
      created_at: "2026-11-01T09:00:00Z",
      parquet_ready: false,
    },
  },
];

const availableRecommendations = {
  recommendation_version: 1 as const,
  status: "available" as const,
  items: [
    {
      title: "Review the measured revenue pattern",
      finding: {
        text: "Revenue was 865.50.",
        evidence: [
          {
            result_id: "f1111111-1111-4111-8111-111111111111",
            metric: "revenue" as const,
            label: "Revenue result",
          },
        ],
      },
      interpretation: { text: "The result may reflect normal period variation." },
      action: {
        text: "Review the measured pattern with the team.",
        execution: "advisory_only" as const,
        requires_human_approval: true as const,
      },
      confidence: "medium" as const,
      limitations: ["The data does not establish the cause of the change."],
    },
  ],
  withheld_count: 0,
  limitations: [],
};

const succeeded: Analysis = {
  id: "analysis-1",
  project_id: "project-1",
  dataset_id: "dataset-1",
  dataset_version_id: "version-1",
  status: "succeeded",
  request_text: "What was total revenue?",
  plan: {
    plan_version: 1,
    status: "planned",
    objective: "Answer the question from persisted results.",
    steps: [
      {
        step_number: 1,
        rationale: "Use the KPI tool.",
        call: { tool: "calculate_kpi", dataset_id: "dataset-1", metric: "revenue" },
      },
    ],
    required_inputs: [],
    assumptions: [],
    limitations: ["Returns were excluded."],
    clarifying_question: null,
  },
  answer: {
    status: "succeeded",
    summary: "Revenue is available from the stored result.",
    observations: [
      {
        text: "Revenue totalled 865.50.",
        result_ids: ["f1111111-1111-4111-8111-111111111111"],
        metric: "revenue",
      },
    ],
    clarifying_question: null,
    missing_data: [],
    limitations: ["Returns were excluded."],
    recommendations: availableRecommendations,
  },
  steps: [
    {
      step_name: "run",
      status: "started",
      tool: null,
      summary: null,
      result_ids: [],
      error_code: null,
      created_at: "2026-11-01T10:00:00Z",
    },
    {
      step_name: "tool",
      status: "ok",
      tool: "calculate_kpi",
      summary: "Persisted revenue result for dataset version 1.",
      result_ids: ["f1111111-1111-4111-8111-111111111111"],
      error_code: null,
      created_at: "2026-11-01T10:00:01Z",
    },
    {
      step_name: "answer",
      status: "succeeded",
      tool: null,
      summary: null,
      result_ids: [],
      error_code: null,
      created_at: "2026-11-01T10:00:02Z",
    },
  ],
  error_code: null,
  error_message: null,
  created_at: "2026-11-01T10:00:00Z",
  started_at: "2026-11-01T10:00:00Z",
  finished_at: "2026-11-01T10:00:02Z",
};

const needsInput: Analysis = {
  ...succeeded,
  status: "needs_input",
  answer: {
    status: "needs_input",
    summary: "More information is needed before this analysis can run.",
    observations: [],
    clarifying_question: "Which column holds the order date?",
    missing_data: ["order date column"],
    limitations: [],
    recommendations: {
      recommendation_version: 1,
      status: "unavailable",
      items: [],
      withheld_count: 0,
      limitations: ["No completed analysis is available."],
    },
  },
};

const failed: Analysis = {
  ...succeeded,
  status: "failed",
  answer: null,
  error_code: "AGENT_TOOL_FAILED",
  error_message: "The analysis service could not be reached.",
};

function renderComposer(
  overrides: Partial<React.ComponentProps<typeof AnalysisComposer>> = {},
) {
  return renderToStaticMarkup(
    React.createElement(AnalysisComposer, {
      datasets,
      isSubmitting: false,
      onChangeRequestText: () => undefined,
      onRetryDatasets: () => undefined,
      onSelectDataset: () => undefined,
      onSubmit: () => undefined,
      requestText: "What was total revenue?",
      selectedDatasetId: "dataset-1",
      ...overrides,
    }),
  );
}

function renderRun(
  analysis: Analysis,
  overrides: Partial<React.ComponentProps<typeof AnalysisRunPanel>> = {},
) {
  return renderToStaticMarkup(
    React.createElement(AnalysisRunPanel, {
      analysis,
      onAskAnother: () => undefined,
      onSaveDashboard: () => undefined,
      saveFailure: null,
      savingResultId: null,
      ...overrides,
    }),
  );
}

describe("AnalysisComposer", () => {
  it("renders labelled dataset and question inputs with a bounded counter", () => {
    const markup = renderComposer();

    expect(markup).toContain('for="analysis-dataset"');
    expect(markup).toContain('for="analysis-question"');
    expect(markup).toContain("Sales data");
    expect(markup).toContain("Preparing data (preparing)");
    expect(markup).toContain("23/2000");
    expect(markup).toContain("Run analysis");
    expect(markup).toContain("never applies it");
  });

  it("disables the primary action when the question is empty", () => {
    const markup = renderComposer({ requestText: "" });

    expect(markup).toContain("disabled");
    expect(markup).toContain("0/2000");
  });

  it("explains when the selected dataset is still being prepared", () => {
    const markup = renderComposer({ selectedDatasetId: "dataset-2" });

    expect(markup).toContain("still being prepared");
  });

  it("shows the empty dataset state with a refresh action", () => {
    const markup = renderComposer({ datasets: [], selectedDatasetId: "" });

    expect(markup).toContain("No datasets yet");
    expect(markup).toContain("Refresh datasets");
  });
});

describe("AnalysisRunPanel", () => {
  it("shows honest progress and the recorded steps while active", () => {
    const markup = renderRun({ ...succeeded, status: "running", answer: null });

    expect(markup).toContain("In progress");
    expect(markup).toContain("Polling for steps");
    expect(markup).toContain("Analysis started");
    expect(markup).toContain("Tool · calculate_kpi");
    expect(markup).toContain("Persisted revenue result");
  });

  it("renders the grounded answer with evidence and a dashboard handoff", () => {
    const markup = renderRun(succeeded);

    expect(markup).toContain("Complete");
    expect(markup).toContain("Revenue is available from the stored result.");
    expect(markup).toContain("Revenue totalled 865.50.");
    expect(markup).toContain("Evidence · f1111111-1111-4111-8111-111111111111");
    expect(markup).toContain("Save as dashboard");
    expect(markup).toContain("Returns were excluded.");
  });

  it("asks one clarifying question and shows no numbers for needs_input", () => {
    const markup = renderRun(needsInput);

    expect(markup).toContain("Needs input");
    expect(markup).toContain("Which column holds the order date?");
    expect(markup).toContain("order date column");
    expect(markup).toContain("No numbers are shown");
    expect(markup).not.toContain("865.50");
    expect(markup).not.toContain("Save as dashboard");
  });

  it("shows a safe failure message and a retry action", () => {
    const markup = renderRun(failed);

    expect(markup).toContain("The analysis service could not be reached.");
    expect(markup).toContain("AGENT_TOOL_FAILED");
    expect(markup).toContain("Try again");
  });

  it("surfaces a dashboard save failure without hiding the answer", () => {
    const markup = renderRun(succeeded, {
      saveFailure: {
        message: "The dashboard could not be saved.",
        nextStep: "Retry the save.",
        requestId: "req_dashboard",
      },
    });

    expect(markup).toContain("The dashboard could not be saved.");
    expect(markup).toContain("Request ID: req_dashboard");
    expect(markup).toContain("Revenue totalled 865.50.");
  });
});

function renderEvaluationOutcome(analysis: Analysis) {
  return renderToStaticMarkup(
    React.createElement(
      React.Fragment,
      null,
      React.createElement(AnalysisRunPanel, {
        analysis,
        onAskAnother: () => undefined,
        onSaveDashboard: () => undefined,
        saveFailure: null,
        savingResultId: null,
      }),
      React.createElement(AnalysisNotice),
    ),
  );
}

describe("Phase 7.5 evaluation outcomes", () => {
  it("renders the supported KPI answer with evidence and the third-party notice", () => {
    const markup = renderEvaluationOutcome(succeeded);

    expect(markup).toContain("Revenue totalled 865.50.");
    expect(markup).toContain("Evidence · f1111111-1111-4111-8111-111111111111");
    expect(markup).toContain("third-party LLM provider");
    expect(markup).toContain("persisted result");
  });

  it("renders the needs_input outcome without numbers and keeps the notice", () => {
    const markup = renderEvaluationOutcome(needsInput);

    expect(markup).toContain("Which column holds the order date?");
    expect(markup).toContain("No numbers are shown");
    expect(markup).toContain("third-party LLM provider");
    expect(markup).not.toContain("865.50");
  });

  it("renders the tool-failure outcome safely and keeps the notice", () => {
    const markup = renderEvaluationOutcome(failed);

    expect(markup).toContain("The analysis service could not be reached.");
    expect(markup).toContain("AGENT_TOOL_FAILED");
    expect(markup).toContain("Try again");
    expect(markup).toContain("third-party LLM provider");
  });
});

describe("AnalysisAnswerPanel", () => {
  it("renders nothing when the run has no answer", () => {
    expect(
      renderToStaticMarkup(
        React.createElement(AnalysisAnswerPanel, {
          analysis: failed,
          onSaveDashboard: () => undefined,
          saveFailure: null,
          savingResultId: null,
        }),
      ),
    ).toBe("");
  });
});

describe("RecommendationSetPanel", () => {
  it("renders fact, hypothesis, action, evidence, limitations, and advisory boundary", () => {
    const markup = renderToStaticMarkup(
      React.createElement(RecommendationSetPanel, {
        recommendations: availableRecommendations,
      }),
    );

    expect(markup).toContain("Measured fact");
    expect(markup).toContain("Hypothesis");
    expect(markup).toContain("Suggested next step");
    expect(markup).toContain("f1111111-1111-4111-8111-111111111111");
    expect(markup).toContain("The data does not establish the cause");
    expect(markup).toContain("Advisory only — requires human approval");
    expect(markup).not.toContain("Execute recommendation");
    expect(markup).not.toContain("Approve recommendation");
  });

  it("renders withheld and unavailable states without recommendation cards", () => {
    const withheld = renderToStaticMarkup(
      React.createElement(RecommendationSetPanel, {
        recommendations: {
          recommendation_version: 1,
          status: "withheld",
          items: [],
          withheld_count: 2,
          limitations: ["Unsupported recommendations were withheld."],
        },
      }),
    );
    const unavailable = renderToStaticMarkup(
      React.createElement(RecommendationSetPanel, {
        recommendations: {
          recommendation_version: 1,
          status: "unavailable",
          items: [],
          withheld_count: 0,
          limitations: ["No completed analysis is available."],
        },
      }),
    );

    expect(withheld).toContain("Withheld");
    expect(withheld).toContain("Unsupported recommendations were withheld.");
    expect(unavailable).toContain("Unavailable");
    expect(unavailable).toContain("No completed analysis is available.");
    expect(withheld).not.toContain("Measured fact");
    expect(unavailable).not.toContain("Measured fact");
  });
});

describe("analysis supporting copy", () => {
  it("states the third-party LLM and persisted-result policy", () => {
    const markup = renderToStaticMarkup(React.createElement(AnalysisNotice));

    expect(markup).toContain("third-party LLM provider");
    expect(markup).toContain("persisted result");
  });

  it("shows a friendly empty state before the first question", () => {
    const markup = renderToStaticMarkup(React.createElement(AnalysisEmptyHint));

    expect(markup).toContain("No analysis yet");
    expect(markup).toContain("What was total revenue last month?");
  });
});
