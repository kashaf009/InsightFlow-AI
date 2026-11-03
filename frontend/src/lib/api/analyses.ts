import { apiRequest } from "./client";
import type { DashboardDetail, DashboardSpec } from "./dashboards";
import type { RunStatus } from "./datasets";
import type { MetricName } from "./metrics";

export type AnalysisAnswerStatus = "succeeded" | "needs_input" | "failed";
export type AnalysisToolStatus = "ok" | "needs_input" | "error";
export type AnalysisPlanStatus = "planned" | "needs_input";
export type RecommendationStatus = "available" | "withheld" | "unavailable";

export type RecommendationEvidence = {
  result_id: string;
  metric: MetricName | null;
  label: string | null;
};

export type Recommendation = {
  title: string;
  finding: {
    text: string;
    evidence: RecommendationEvidence[];
  };
  interpretation: {
    text: string;
  };
  action: {
    text: string;
    execution: "advisory_only";
    requires_human_approval: true;
  };
  confidence: "low" | "medium" | "high";
  limitations: string[];
};

export type RecommendationSet = {
  recommendation_version: 1;
  status: RecommendationStatus;
  items: Recommendation[];
  withheld_count: number;
  limitations: string[];
};

export type AnalysisPlanCall = {
  tool: string;
  dataset_id: string;
  [key: string]: unknown;
};

export type AnalysisPlanStep = {
  step_number: number;
  rationale: string;
  call: AnalysisPlanCall;
};

export type AnalysisPlan = {
  plan_version: number;
  status: AnalysisPlanStatus;
  objective: string;
  steps: AnalysisPlanStep[];
  required_inputs: string[];
  assumptions: string[];
  limitations: string[];
  clarifying_question: string | null;
};

export type AnalysisObservation = {
  text: string;
  result_ids: string[];
  metric: MetricName | null;
};

export type AnalysisAnswer = {
  status: AnalysisAnswerStatus;
  summary: string;
  observations: AnalysisObservation[];
  clarifying_question: string | null;
  missing_data: string[];
  limitations: string[];
  recommendations: RecommendationSet;
};

export type AnalysisToolSummary = {
  tool: string;
  status: AnalysisToolStatus;
  summary: string;
  result_ids: string[];
  error_code: string | null;
};

export type AnalysisStepEvent = {
  step_name: string;
  status: string;
  tool: string | null;
  summary: string | null;
  result_ids: string[];
  error_code: string | null;
  created_at: string;
};

export type Analysis = {
  id: string;
  project_id: string;
  dataset_id: string | null;
  dataset_version_id: string | null;
  status: RunStatus;
  request_text: string | null;
  plan: AnalysisPlan | null;
  answer: AnalysisAnswer | null;
  steps: AnalysisStepEvent[];
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type AnalysisCreateRequest = {
  request_text: string;
  version_id?: string;
};

export type AnalysisDashboardCreateRequest = {
  title: string;
  spec: DashboardSpec;
};

export function createAnalysis(
  accessToken: string,
  datasetId: string,
  request: AnalysisCreateRequest,
): Promise<Analysis> {
  return apiRequest<Analysis>(
    `/datasets/${encodeURIComponent(datasetId)}/analyses`,
    accessToken,
    { body: JSON.stringify(request), method: "POST" },
  );
}

export function getAnalysis(accessToken: string, analysisId: string): Promise<Analysis> {
  return apiRequest<Analysis>(`/analyses/${encodeURIComponent(analysisId)}`, accessToken);
}

export function saveAnalysisDashboard(
  accessToken: string,
  analysisId: string,
  request: AnalysisDashboardCreateRequest,
): Promise<DashboardDetail> {
  return apiRequest<DashboardDetail>(
    `/analyses/${encodeURIComponent(analysisId)}/dashboard`,
    accessToken,
    { body: JSON.stringify(request), method: "POST" },
  );
}

export function isAnalysisRunning(status: RunStatus): boolean {
  return status === "queued" || status === "running";
}

export const METRIC_LABELS: Record<MetricName, string> = {
  revenue: "Revenue",
  units_sold: "Units sold",
  order_count: "Order count",
  average_order_value: "Average order value",
};

export function analysisDashboardRequest(
  observation: AnalysisObservation,
): AnalysisDashboardCreateRequest | null {
  const resultId = observation.result_ids[0];
  if (!resultId || !observation.metric) return null;
  const label = METRIC_LABELS[observation.metric];
  return {
    title: `${label} from analysis`,
    spec: {
      spec_version: 1,
      widgets: [
        {
          id: `${observation.metric.replace(/_/g, "-")}-kpi`,
          type: "kpi",
          title: label,
          result_id: resultId,
          metric: observation.metric,
        },
      ],
    },
  };
}
