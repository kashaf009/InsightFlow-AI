import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./client";
import type { DashboardSpec } from "./dashboards";
import {
  analysisDashboardRequest,
  createAnalysis,
  getAnalysis,
  isAnalysisRunning,
  saveAnalysisDashboard,
  type Analysis,
} from "./analyses";

const analysis: Analysis = {
  id: "analysis-1",
  project_id: "project-1",
  dataset_id: "dataset-1",
  dataset_version_id: "version-1",
  status: "succeeded",
  request_text: "What was total revenue?",
  plan: {
    plan_version: 1,
    status: "planned",
    objective: "Answer from persisted results.",
    steps: [
      {
        step_number: 1,
        rationale: "Use the KPI tool.",
        call: { tool: "calculate_kpi", dataset_id: "dataset-1", metric: "revenue" },
      },
    ],
    required_inputs: [],
    assumptions: [],
    limitations: [],
    clarifying_question: null,
  },
  answer: {
    status: "succeeded",
    summary: "Revenue is available from the stored result.",
    observations: [
      {
        text: "Revenue totalled 865.50.",
        result_ids: ["result-1"],
        metric: "revenue",
      },
    ],
    clarifying_question: null,
    missing_data: [],
    limitations: [],
    recommendations: {
      recommendation_version: 1,
      status: "available",
      items: [
        {
          title: "Review revenue",
          finding: {
            text: "Revenue was 865.50.",
            evidence: [{ result_id: "result-1", metric: "revenue", label: "Revenue" }],
          },
          interpretation: { text: "The result may reflect period variation." },
          action: {
            text: "Review the measured pattern.",
            execution: "advisory_only",
            requires_human_approval: true,
          },
          confidence: "medium",
          limitations: ["The data does not establish a cause."],
        },
      ],
      withheld_count: 0,
      limitations: [],
    },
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
  ],
  error_code: null,
  error_message: null,
  created_at: "2026-11-01T10:00:00Z",
  started_at: "2026-11-01T10:00:01Z",
  finished_at: "2026-11-01T10:00:02Z",
};

describe("analyses API client", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("starts an analysis for an owned dataset", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ ...analysis, status: "queued" }), {
          status: 202,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(
      createAnalysis("access-token", "dataset 1", {
        request_text: "What was total revenue?",
        version_id: "version-1",
      }),
    ).resolves.toMatchObject({ id: "analysis-1", status: "queued" });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/datasets/dataset%201/analyses",
      expect.objectContaining({
        body: JSON.stringify({
          request_text: "What was total revenue?",
          version_id: "version-1",
        }),
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
        method: "POST",
      }),
    );
  });

  it("polls one owner-scoped analysis", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(analysis), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(getAnalysis("access-token", "analysis 1")).resolves.toMatchObject({
      id: "analysis-1",
      answer: { status: "succeeded" },
    });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/analyses/analysis%201",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer access-token" }),
      }),
    );
  });

  it("saves a dashboard from an analysis result", async () => {
    const spec: DashboardSpec = {
      spec_version: 1,
      widgets: [
        {
          id: "revenue-kpi",
          type: "kpi",
          title: "Revenue",
          result_id: "result-1",
          metric: "revenue",
        },
      ],
    };
    const dashboard = {
      id: "dashboard-1",
      project_id: "project-1",
      dataset_id: "dataset-1",
      dataset_name: "Sales data",
      title: "Revenue from analysis",
      spec,
      widgets: [],
      created_at: "2026-11-01T10:00:00Z",
      updated_at: "2026-11-01T10:00:00Z",
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(dashboard), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(
      saveAnalysisDashboard("access-token", "analysis-1", {
        title: "Revenue from analysis",
        spec,
      }),
    ).resolves.toMatchObject({ id: "dashboard-1" });

    expect(fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/analyses/analysis-1/dashboard",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("surfaces ownership failures with the shared error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "AGENT_ANALYSIS_NOT_FOUND",
              message: "Analysis not found.",
              next_step: "Check the analysis ID and try again.",
              request_id: "req_analysis",
            },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(getAnalysis("access-token", "missing")).rejects.toMatchObject({
      code: "AGENT_ANALYSIS_NOT_FOUND",
      requestId: "req_analysis",
      status: 404,
    });
    await expect(getAnalysis("access-token", "missing")).rejects.toBeInstanceOf(ApiError);
  });

  it("builds a single-widget dashboard request from a cited observation", () => {
    expect(analysisDashboardRequest(analysis.answer!.observations[0])).toEqual({
      title: "Revenue from analysis",
      spec: {
        spec_version: 1,
        widgets: [
          {
            id: "revenue-kpi",
            type: "kpi",
            title: "Revenue",
            result_id: "result-1",
            metric: "revenue",
          },
        ],
      },
    });
    expect(
      analysisDashboardRequest({ metric: null, result_ids: ["result-1"], text: "x" }),
    ).toBeNull();
    expect(
      analysisDashboardRequest({ metric: "revenue", result_ids: [], text: "x" }),
    ).toBeNull();
  });

  it("treats only queued and running analyses as active", () => {
    expect(isAnalysisRunning("queued")).toBe(true);
    expect(isAnalysisRunning("running")).toBe(true);
    expect(isAnalysisRunning("needs_input")).toBe(false);
    expect(isAnalysisRunning("succeeded")).toBe(false);
    expect(isAnalysisRunning("failed")).toBe(false);
    expect(isAnalysisRunning("interrupted")).toBe(false);
  });
});
