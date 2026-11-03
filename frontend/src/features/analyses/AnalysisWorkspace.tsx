"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useCallback, useEffect, useState } from "react";

import {
  EmptyState,
  ErrorState,
  formatDate,
  isSessionError,
  SkeletonBlock,
  StatusChip,
  toRequestFailure,
  type RequestFailure,
} from "@/features/datasets/DatasetStates";
import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";
import {
  analysisDashboardRequest,
  createAnalysis,
  getAnalysis,
  isAnalysisRunning,
  METRIC_LABELS,
  saveAnalysisDashboard,
  type Analysis,
  type AnalysisObservation,
  type Recommendation,
  type RecommendationSet,
} from "@/lib/api/analyses";
import {
  listProjectDatasets,
  type DatasetSummary,
  type RunStatus,
} from "@/lib/api/datasets";

export const ANALYSIS_NOTICE =
  "Analysis questions and bounded dataset context are sent to the configured third-party " +
  "LLM provider (Groq, Euri, or a local Ollama endpoint). Every number is computed by a " +
  "deterministic tool and must cite a persisted result.";

const STATUS_LABELS: Record<RunStatus, { label: string; tone: StatusTone }> = {
  queued: { label: "Queued", tone: "muted" },
  running: { label: "In progress", tone: "neutral" },
  needs_input: { label: "Needs input", tone: "warning" },
  succeeded: { label: "Complete", tone: "positive" },
  failed: { label: "Failed", tone: "warning" },
  interrupted: { label: "Interrupted", tone: "warning" },
};

type StatusTone = "neutral" | "positive" | "warning" | "muted";

export function AnalysisWorkspace({
  accessToken,
  onSessionExpired,
  projectId,
}: {
  accessToken: string;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const router = useRouter();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetsFailure, setDatasetsFailure] = useState<RequestFailure | null>(null);
  const [isLoadingDatasets, setIsLoadingDatasets] = useState(true);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [requestText, setRequestText] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [savingResultId, setSavingResultId] = useState<string | null>(null);
  const [saveFailure, setSaveFailure] = useState<RequestFailure | null>(null);

  const loadDatasets = useCallback(async () => {
    setIsLoadingDatasets(true);
    setDatasetsFailure(null);
    try {
      const response = await listProjectDatasets(accessToken, projectId);
      setDatasets(response.items);
      setSelectedDatasetId((current) => {
        if (current && response.items.some((item) => item.id === current)) return current;
        return response.items.find((item) => item.raw_version.parquet_ready)?.id ?? "";
      });
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setDatasetsFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoadingDatasets(false);
    }
  }, [accessToken, onSessionExpired, projectId]);

  useEffect(() => {
    void loadDatasets();
  }, [loadDatasets]);

  useEffect(() => {
    if (!analysis || !isAnalysisRunning(analysis.status)) return;
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      try {
        const next = await getAnalysis(accessToken, analysis.id);
        if (!cancelled) setAnalysis(next);
      } catch (error) {
        if (cancelled) return;
        if (isSessionError(error)) {
          onSessionExpired();
        } else {
          setFailure(toRequestFailure(error));
        }
      }
    }, 1_200);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [accessToken, analysis, onSessionExpired]);

  async function handleSubmit(nextRequestText: string) {
    if (!selectedDatasetId || !nextRequestText.trim()) return;
    setIsSubmitting(true);
    setFailure(null);
    setSaveFailure(null);
    setAnalysis(null);
    try {
      const created = await createAnalysis(accessToken, selectedDatasetId, {
        request_text: nextRequestText.trim(),
      });
      setAnalysis(created);
      setRequestText(nextRequestText);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setFailure(toRequestFailure(error));
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleSaveDashboard(observation: AnalysisObservation) {
    if (!analysis) return;
    const request = analysisDashboardRequest(observation);
    if (!request) return;
    const resultId = observation.result_ids[0] ?? null;
    setSavingResultId(resultId);
    setSaveFailure(null);
    try {
      const dashboard = await saveAnalysisDashboard(accessToken, analysis.id, request);
      router.push(`/dashboards/${encodeURIComponent(dashboard.id)}`);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setSaveFailure(toRequestFailure(error));
      }
    } finally {
      setSavingResultId(null);
    }
  }

  function resetAnalysis() {
    setAnalysis(null);
    setFailure(null);
    setSaveFailure(null);
    setRequestText("");
  }

  return (
    <WorkspaceShell
      activeSection="analysis"
      datasetsHref={`/projects/${encodeURIComponent(projectId)}/datasets/upload`}
      projectId={projectId}
    >
      <section className="mx-auto flex w-full max-w-[1100px] flex-col gap-6 px-5 py-8 sm:px-6 lg:px-8 lg:py-10">
        <header className="flex flex-col gap-2">
          <nav
            aria-label="Breadcrumb"
            className="flex flex-wrap items-center gap-2 text-[12px] text-[#717973]"
          >
            <Link className="transition-colors hover:text-[#1b1c19]" href="/projects">
              Projects
            </Link>
            <span aria-hidden="true" className="text-[#c1c8c1]">
              /
            </span>
            <span className="font-medium text-[#1b1c19]">Analysis</span>
          </nav>
          <h1 className="font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#1b1c19] sm:text-[38px] sm:leading-[46px]">
            Analysis
          </h1>
          <p className="max-w-2xl text-[16px] leading-[26px] text-[#4f6356]">
            Ask a question about one dataset. The agent plans tool steps, runs
            deterministic calculations, and cites the persisted result behind every
            number.
          </p>
        </header>

        {isLoadingDatasets ? (
          <SkeletonBlock className="h-[260px]" />
        ) : datasetsFailure ? (
          <ErrorState
            failure={datasetsFailure}
            onRetry={() => void loadDatasets()}
            title="Datasets could not be loaded"
          />
        ) : (
          <AnalysisComposer
            datasets={datasets}
            isSubmitting={isSubmitting}
            onChangeRequestText={setRequestText}
            onRetryDatasets={() => void loadDatasets()}
            onSelectDataset={setSelectedDatasetId}
            onSubmit={(text) => void handleSubmit(text)}
            requestText={requestText}
            selectedDatasetId={selectedDatasetId}
          />
        )}

        {failure ? (
          <ErrorState
            failure={failure}
            onRetry={() => {
              if (analysis) {
                setFailure(null);
              } else {
                void handleSubmit(requestText);
              }
            }}
            title="The analysis request failed"
          />
        ) : null}

        {analysis ? (
          <AnalysisRunPanel
            analysis={analysis}
            onAskAnother={resetAnalysis}
            onSaveDashboard={(observation) => void handleSaveDashboard(observation)}
            saveFailure={saveFailure}
            savingResultId={savingResultId}
          />
        ) : null}

        {!analysis && !failure && !isLoadingDatasets && !datasetsFailure ? (
          <AnalysisEmptyHint />
        ) : null}

        <AnalysisNotice />
      </section>
    </WorkspaceShell>
  );
}

export function AnalysisComposer({
  datasets,
  isSubmitting,
  onChangeRequestText,
  onRetryDatasets,
  onSelectDataset,
  onSubmit,
  requestText,
  selectedDatasetId,
}: {
  datasets: DatasetSummary[];
  isSubmitting: boolean;
  onChangeRequestText: (value: string) => void;
  onRetryDatasets: () => void;
  onSelectDataset: (value: string) => void;
  onSubmit: (requestText: string) => void;
  requestText: string;
  selectedDatasetId: string;
}) {
  const selected = datasets.find((dataset) => dataset.id === selectedDatasetId);
  const isReady = selected?.raw_version.parquet_ready ?? false;
  const canSubmit =
    Boolean(selectedDatasetId) && isReady && requestText.trim().length > 0;

  return (
    <section
      aria-labelledby="analysis-composer-title"
      className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6"
    >
      <div className="flex flex-col gap-1">
        <h2
          className="font-display text-[22px] leading-7 text-[#1b1c19]"
          id="analysis-composer-title"
        >
          Ask about your data
        </h2>
        <p className="text-[13px] leading-5 text-[#717973]">
          One dataset per question. The answer stays tied to this run.
        </p>
      </div>

      {datasets.length === 0 ? (
        <div className="mt-5 flex flex-col items-start gap-4">
          <EmptyState
            icon="analytics"
            message="Upload a CSV or Excel file first. The analysis workspace needs one ready dataset."
            title="No datasets yet"
          />
          <button
            className="inline-flex items-center gap-2 rounded-lg border border-[#c1c8c1] bg-white px-4 py-2 text-[14px] font-semibold text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            onClick={onRetryDatasets}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              refresh
            </span>
            Refresh datasets
          </button>
        </div>
      ) : (
        <form
          className="mt-5 flex flex-col gap-5"
          onSubmit={(event) => {
            event.preventDefault();
            if (canSubmit) onSubmit(requestText);
          }}
        >
          <div className="flex flex-col gap-2">
            <label
              className="text-[13px] font-medium text-[#414943]"
              htmlFor="analysis-dataset"
            >
              Dataset
            </label>
            <select
              className="h-11 w-full rounded-lg border border-[#c1c8c1] bg-white px-3 text-[14px] text-[#1b1c19] focus:border-[#47715b] focus:outline-none focus:ring-2 focus:ring-[#47715b]/30"
              disabled={isSubmitting}
              id="analysis-dataset"
              onChange={(event) => onSelectDataset(event.target.value)}
              value={selectedDatasetId}
            >
              <option value="">Choose a dataset</option>
              {datasets.map((dataset) => (
                <option key={dataset.id} value={dataset.id}>
                  {dataset.name}
                  {dataset.raw_version.parquet_ready ? "" : " (preparing)"}
                </option>
              ))}
            </select>
            {selected && !isReady ? (
              <p className="text-[12px] leading-5 text-[#932a22]">
                This dataset is still being prepared. Wait for ingestion to finish, then
                retry.
              </p>
            ) : null}
          </div>

          <div className="flex flex-col gap-2">
            <div className="flex items-baseline justify-between gap-3">
              <label
                className="text-[13px] font-medium text-[#414943]"
                htmlFor="analysis-question"
              >
                Your question
              </label>
              <span className="text-[12px] text-[#717973]">
                {requestText.length}/2000
              </span>
            </div>
            <textarea
              className="min-h-[112px] w-full resize-y rounded-lg border border-[#c1c8c1] bg-white px-3 py-2.5 text-[14px] leading-6 text-[#1b1c19] placeholder:text-[#717973] focus:border-[#47715b] focus:outline-none focus:ring-2 focus:ring-[#47715b]/30"
              disabled={isSubmitting}
              id="analysis-question"
              maxLength={2000}
              onChange={(event) => onChangeRequestText(event.target.value)}
              placeholder="What was total revenue last month, and which region contributed most?"
              value={requestText}
            />
          </div>

          <div className="flex flex-col items-start justify-between gap-3 border-t border-[#e3e3dd] pt-4 sm:flex-row sm:items-center">
            <p className="text-[12px] leading-5 text-[#717973]">
              The agent can preview cleaning but never applies it.
            </p>
            <button
              className="inline-flex items-center gap-2 self-start rounded-lg bg-[#47715b] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              disabled={!canSubmit || isSubmitting}
              type="submit"
            >
              <span aria-hidden="true" className="home-icon text-[18px]">
                {isSubmitting ? "hourglass_top" : "send"}
              </span>
              {isSubmitting ? "Starting analysis…" : "Run analysis"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

export function AnalysisRunPanel({
  analysis,
  onAskAnother,
  onSaveDashboard,
  saveFailure,
  savingResultId,
}: {
  analysis: Analysis;
  onAskAnother: () => void;
  onSaveDashboard: (observation: AnalysisObservation) => void;
  saveFailure: RequestFailure | null;
  savingResultId: string | null;
}) {
  const status = STATUS_LABELS[analysis.status];
  const isActive = isAnalysisRunning(analysis.status);
  const answer = analysis.answer;

  return (
    <section aria-live="polite" className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <StatusChip tone={status.tone}>{status.label}</StatusChip>
              {isActive ? (
                <span className="inline-flex items-center gap-1.5 text-[12px] text-[#4f6356]">
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#2f5844]"
                  />
                  Polling for steps
                </span>
              ) : null}
              <span className="text-[12px] text-[#717973]">
                Started {formatDate(analysis.created_at)}
              </span>
            </div>
            <h2 className="mt-2 font-display text-[22px] leading-7 text-[#1b1c19]">
              {analysis.request_text ?? "Analysis request"}
            </h2>
            {analysis.plan?.objective ? (
              <p className="mt-1 max-w-2xl text-[13px] leading-6 text-[#4f6356]">
                {analysis.plan.objective}
              </p>
            ) : null}
          </div>
          <button
            className="inline-flex shrink-0 items-center gap-2 self-start rounded-lg border border-[#c1c8c1] bg-white px-3.5 py-2 text-[13px] font-semibold text-[#414943] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            onClick={onAskAnother}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              add
            </span>
            Ask another question
          </button>
        </div>

        {isActive ? (
          <div
            aria-busy="true"
            aria-label="Analysis in progress"
            className="rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-4 text-[13px] leading-6 text-[#414943]"
            role="status"
          >
            The agent is planning and running read-only tools. Steps appear here as they
            are recorded.
          </div>
        ) : null}

        <AnalysisStepList steps={analysis.steps} />
      </div>

      {answer && answer.status !== "failed" ? (
        <AnalysisAnswerPanel
          analysis={analysis}
          onSaveDashboard={onSaveDashboard}
          saveFailure={saveFailure}
          savingResultId={savingResultId}
        />
      ) : analysis.status === "failed" ? (
        <div
          className="rounded-xl border border-[#ffdad6] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6"
          role="alert"
        >
          <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
            {analysis.error_message ?? "The analysis could not be completed."}
          </h2>
          <p className="mt-2 text-[13px] leading-6 text-[#414943]">
            Retry with the same question, or start a new analysis after checking the
            dataset.
          </p>
          {analysis.error_code ? (
            <code className="mt-3 inline-flex rounded bg-[#fdf0ee] px-2 py-1 font-mono text-[12px] text-[#932a22]">
              {analysis.error_code}
            </code>
          ) : null}
          <div className="mt-4">
            <button
              className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-4 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              onClick={onAskAnother}
              type="button"
            >
              <span aria-hidden="true" className="home-icon text-[18px]">
                refresh
              </span>
              Try again
            </button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

function AnalysisStepList({ steps }: { steps: Analysis["steps"] }) {
  if (steps.length === 0) {
    return (
      <p className="rounded-lg border border-dashed border-[#c1c8c1] bg-[#faf9f3] p-4 text-[13px] text-[#717973]">
        No steps recorded yet.
      </p>
    );
  }

  return (
    <ol aria-label="Analysis steps" className="flex flex-col gap-2">
      {steps.map((step, index) => (
        <li
          className="flex flex-col gap-1 rounded-lg border border-[#e3e3dd] bg-[#faf9f3] p-3 sm:flex-row sm:items-start sm:gap-3"
          key={`${step.step_name}-${step.created_at}-${index}`}
        >
          <div className="flex min-w-0 flex-1 items-start gap-3">
            <span
              aria-hidden="true"
              className={`mt-1 h-2 w-2 shrink-0 rounded-full ${
                step.status === "error" || step.status === "failed"
                  ? "bg-[#932a22]"
                  : step.status === "ok" || step.status === "succeeded"
                    ? "bg-[#2f5844]"
                    : "bg-[#c1c8c1]"
              }`}
            />
            <div className="min-w-0">
              <p className="text-[13px] font-semibold text-[#1b1c19]">
                {stepLabel(step)}
              </p>
              {step.summary ? (
                <p className="mt-0.5 text-[12px] leading-5 text-[#4f6356]">
                  {step.summary}
                </p>
              ) : null}
              {step.result_ids.length > 0 ? (
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {step.result_ids.map((resultId) => (
                    <span
                      className="inline-flex max-w-full items-center truncate rounded bg-white px-1.5 py-0.5 font-mono text-[11px] text-[#414943]"
                      key={resultId}
                      title={`Persisted result ${resultId}`}
                    >
                      Result {resultId}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2 pl-5 text-[11px] text-[#717973] sm:pl-0">
            <span className="rounded bg-white px-1.5 py-0.5">{step.status}</span>
            <span>{formatDate(step.created_at)}</span>
          </div>
        </li>
      ))}
    </ol>
  );
}

function stepLabel(step: Analysis["steps"][number]): string {
  if (step.step_name === "plan") return "Plan prepared";
  if (step.step_name === "retry")
    return step.tool ? `Retrying ${step.tool}` : "Retrying tool";
  if (step.step_name === "tool") return step.tool ? `Tool · ${step.tool}` : "Tool call";
  if (step.step_name === "answer") return "Answer prepared";
  if (step.step_name === "run") {
    if (step.status === "started") return "Analysis started";
    if (step.status === "succeeded") return "Analysis completed";
    if (step.status === "needs_input") return "Waiting for your input";
    if (step.status === "failed") return "Analysis stopped";
    return "Analysis updated";
  }
  return step.step_name.replace(/_/g, " ");
}

export function AnalysisAnswerPanel({
  analysis,
  onSaveDashboard,
  saveFailure,
  savingResultId,
}: {
  analysis: Analysis;
  onSaveDashboard: (observation: AnalysisObservation) => void;
  saveFailure: RequestFailure | null;
  savingResultId: string | null;
}) {
  const answer = analysis.answer;
  if (!answer) return null;

  if (answer.status === "needs_input") {
    return (
      <section className="rounded-xl border border-[#fadcd9] bg-[#fdf0ee] p-5 sm:p-6">
        <StatusChip tone="warning">Needs input</StatusChip>
        <h2 className="mt-3 font-display text-[22px] leading-7 text-[#1b1c19]">
          One detail is needed before this can run
        </h2>
        <p className="mt-2 text-[15px] leading-7 text-[#414943]">
          {answer.clarifying_question ?? answer.summary}
        </p>
        {answer.missing_data.length > 0 ? (
          <div className="mt-4">
            <h3 className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[#932a22]">
              Missing data
            </h3>
            <ul className="mt-2 flex list-disc flex-col gap-1 pl-5 text-[13px] leading-6 text-[#414943]">
              {answer.missing_data.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null}
        <p className="mt-4 text-[12px] leading-5 text-[#717973]">
          No numbers are shown until the required input is available.
        </p>
      </section>
    );
  }

  return (
    <section className="flex flex-col gap-4 rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <StatusChip tone="positive">Answer</StatusChip>
        {analysis.plan && analysis.plan.limitations.length > 0 ? (
          <span className="text-[12px] text-[#717973]">
            {analysis.plan.limitations.length} stated limitation
            {analysis.plan.limitations.length === 1 ? "" : "s"}
          </span>
        ) : null}
      </div>
      <p className="max-w-3xl text-[15px] leading-7 text-[#1b1c19]">{answer.summary}</p>

      {answer.observations.length > 0 ? (
        <ul className="flex flex-col gap-3">
          {answer.observations.map((observation, index) => {
            const request = analysisDashboardRequest(observation);
            const resultId = observation.result_ids[0] ?? null;
            return (
              <li
                className="rounded-lg border border-[#e3e3dd] bg-[#faf9f3] p-4"
                key={`${observation.text}-${index}`}
              >
                <p className="text-[14px] leading-6 text-[#1b1c19]">{observation.text}</p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  {observation.metric ? (
                    <StatusChip tone="neutral">
                      {METRIC_LABELS[observation.metric]}
                    </StatusChip>
                  ) : null}
                  {observation.result_ids.map((id) => (
                    <span
                      className="inline-flex max-w-full items-center truncate rounded bg-white px-2 py-0.5 font-mono text-[11px] text-[#414943]"
                      key={id}
                      title={`Persisted result ${id}`}
                    >
                      Evidence · {id}
                    </span>
                  ))}
                  {request && resultId ? (
                    <button
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#c1c8c1] bg-white px-2.5 py-1.5 text-[12px] font-semibold text-[#2f5844] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
                      disabled={savingResultId === resultId}
                      onClick={() => onSaveDashboard(observation)}
                      type="button"
                    >
                      <span aria-hidden="true" className="home-icon text-[16px]">
                        dashboard
                      </span>
                      {savingResultId === resultId ? "Saving…" : "Save as dashboard"}
                    </button>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ul>
      ) : null}

      <RecommendationSetPanel recommendations={answer.recommendations} />

      {saveFailure ? (
        <div
          className="rounded-lg border border-[#ffdad6] bg-[#fdf0ee] p-3 text-[13px] leading-6 text-[#932a22]"
          role="alert"
        >
          <p className="font-semibold">{saveFailure.message}</p>
          <p>{saveFailure.nextStep}</p>
          {saveFailure.requestId ? (
            <code className="mt-1 block font-mono text-[11px]">
              Request ID: {saveFailure.requestId}
            </code>
          ) : null}
        </div>
      ) : null}

      {answer.missing_data.length > 0 ? (
        <div>
          <h3 className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[#932a22]">
            Missing data
          </h3>
          <ul className="mt-2 flex list-disc flex-col gap-1 pl-5 text-[13px] leading-6 text-[#414943]">
            {answer.missing_data.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {answer.limitations.length > 0 ? (
        <div>
          <h3 className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[#717973]">
            Limitations
          </h3>
          <ul className="mt-2 flex list-disc flex-col gap-1 pl-5 text-[13px] leading-6 text-[#414943]">
            {answer.limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

export function AnalysisNotice() {
  return (
    <p className="rounded-xl border border-[#e3e3dd] bg-white/60 p-4 text-[12px] leading-5 text-[#717973]">
      {ANALYSIS_NOTICE}
    </p>
  );
}

export function RecommendationSetPanel({
  recommendations,
}: {
  recommendations: RecommendationSet;
}) {
  const isAvailable = recommendations.status === "available";

  return (
    <section
      aria-label="Recommendations"
      className="flex flex-col gap-4 border-t border-[#e3e3dd] pt-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-[20px] leading-7 text-[#1b1c19]">
          {isAvailable ? "Recommendations" : "Recommendation status"}
        </h3>
        <span
          className={`rounded px-2 py-1 text-[11px] font-semibold uppercase tracking-[0.08em] ${
            isAvailable ? "bg-[#d2e8d8] text-[#2f5844]" : "bg-[#fdf0ee] text-[#932a22]"
          }`}
        >
          {recommendationStatusLabel(recommendations.status)}
        </span>
      </div>

      {isAvailable ? (
        <div className="flex flex-col gap-3">
          {recommendations.items.map((recommendation, index) => (
            <RecommendationCard
              key={`${recommendation.title}-${index}`}
              recommendation={recommendation}
            />
          ))}
        </div>
      ) : (
        <p className="rounded-lg border border-[#fadcd9] bg-[#fdf0ee] p-4 text-[13px] leading-6 text-[#414943]">
          {recommendationUnavailableMessage(recommendations)}
        </p>
      )}

      {isAvailable && recommendations.withheld_count > 0 ? (
        <p className="rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-3 text-[12px] leading-5 text-[#414943]">
          {recommendations.withheld_count} recommendation
          {recommendations.withheld_count === 1 ? " was" : "s were"} withheld.
          {recommendations.limitations[0]
            ? ` ${recommendations.limitations[0]}`
            : " Unsupported variants are not displayed."}
        </p>
      ) : null}

      {isAvailable &&
      recommendations.withheld_count === 0 &&
      recommendations.limitations.length > 0 ? (
        <p className="text-[12px] leading-5 text-[#717973]">
          {recommendations.limitations.join(" ")}
        </p>
      ) : null}
    </section>
  );
}

function RecommendationCard({ recommendation }: { recommendation: Recommendation }) {
  return (
    <article className="rounded-lg border border-[#e3e3dd] bg-[#faf9f3] p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h4 className="font-semibold text-[15px] leading-6 text-[#1b1c19]">
          {recommendation.title}
        </h4>
        <span className="rounded bg-white px-2 py-1 text-[11px] font-medium uppercase tracking-[0.08em] text-[#4f6356]">
          {recommendation.confidence} confidence
        </span>
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        <RecommendationDetail label="Measured fact" text={recommendation.finding.text} />
        <RecommendationDetail
          label="Hypothesis"
          text={recommendation.interpretation.text}
        />
        <RecommendationDetail
          label="Suggested next step"
          text={recommendation.action.text}
        />
      </div>

      <div className="mt-4 flex flex-col gap-3 border-t border-[#e3e3dd] pt-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#717973]">
            Evidence
          </p>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {recommendation.finding.evidence.map((evidence) => (
              <span
                className="inline-flex max-w-full items-center truncate rounded bg-white px-2 py-1 font-mono text-[11px] text-[#414943]"
                key={evidence.result_id}
                title={`Persisted result ${evidence.result_id}`}
              >
                {evidence.label ?? "Result"} · {evidence.result_id}
              </span>
            ))}
          </div>
        </div>
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#717973]">
            Limitations
          </p>
          <ul className="mt-1 flex list-disc flex-col gap-1 pl-4 text-[12px] leading-5 text-[#414943]">
            {recommendation.limitations.map((limitation) => (
              <li key={limitation}>{limitation}</li>
            ))}
          </ul>
        </div>
        <p className="inline-flex w-fit rounded bg-[#efeee8] px-2 py-1 text-[11px] font-semibold text-[#4f6356]">
          Advisory only — requires human approval
        </p>
      </div>
    </article>
  );
}

function RecommendationDetail({ label, text }: { label: string; text: string }) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#717973]">
        {label}
      </p>
      <p className="mt-1 text-[13px] leading-5 text-[#414943]">{text}</p>
    </div>
  );
}

function recommendationStatusLabel(status: RecommendationSet["status"]): string {
  if (status === "available") return "Verified";
  if (status === "withheld") return "Withheld";
  return "Unavailable";
}

function recommendationUnavailableMessage(recommendations: RecommendationSet): string {
  return (
    recommendations.limitations[0] ??
    (recommendations.status === "withheld"
      ? "No recommendation passed the evidence checks."
      : "No verified recommendations are available for this analysis.")
  );
}

export function AnalysisEmptyHint() {
  return (
    <EmptyState
      icon="analytics"
      message="Try “What was total revenue last month?” or “Which region contributed the most revenue?” The agent plans read-only tool steps and cites a persisted result for each number."
      title="No analysis yet"
    />
  );
}
