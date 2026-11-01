"use client";

import React, { useCallback, useEffect, useState } from "react";

import {
  DIMENSIONS,
  GRANULARITIES,
  METRICS,
  TABLE_SOURCES,
  WIDGET_TYPES,
  createDashboard,
  getDashboard,
  updateDashboard,
  type DashboardDetail,
  type TableSource,
  type WidgetType,
} from "@/lib/api/dashboards";
import type { DatasetSummary } from "@/lib/api/datasets";
import type { DimensionName, Granularity, MetricName } from "@/lib/api/metrics";
import { queryMetrics } from "@/lib/api/metrics";
import type { RequestFailure } from "@/features/datasets/DatasetStates";
import {
  ErrorState,
  isSessionError,
  toRequestFailure,
} from "@/features/datasets/DatasetStates";

import {
  MissingWidgetDataError,
  buildWidgetQuery,
  defaultWidgetTitle,
  dimensionLabel,
  draftsFromDetail,
  granularityLabel,
  metricLabel,
  moveWidget,
  nextWidgetId,
  previewFromQuery,
  specFromDrafts,
  tableSourceLabel,
  validateBuilderDraft,
  widgetTypeLabel,
  type BuilderErrors,
  type WidgetDraft,
} from "./dashboard-model";
import { WidgetPreviewCard } from "./DashboardWidgetPreview";

const METRIC_HINTS: Record<MetricName, string> = {
  revenue: "Mapped revenue, net or excluding returns",
  units_sold: "Mapped quantity values",
  order_count: "Distinct mapped order IDs",
  average_order_value: "Revenue divided by distinct orders",
};

export function DashboardBuilder({
  accessToken,
  dashboardId,
  datasets,
  datasetsFailure,
  onCancel,
  onRetryDatasets,
  onSaved,
  onSessionExpired,
  projectId,
}: {
  accessToken: string;
  dashboardId?: string;
  datasets: DatasetSummary[];
  datasetsFailure: RequestFailure | null;
  onCancel: () => void;
  onRetryDatasets: () => void;
  onSaved: (detail: DashboardDetail) => void;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const isEditing = Boolean(dashboardId);
  const [title, setTitle] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [detailDatasetName, setDetailDatasetName] = useState("");
  const [widgets, setWidgets] = useState<WidgetDraft[]>([]);
  const [isLoadingDetail, setIsLoadingDetail] = useState(isEditing);
  const [detailFailure, setDetailFailure] = useState<RequestFailure | null>(null);

  const [widgetType, setWidgetType] = useState<WidgetType>("kpi");
  const [metric, setMetric] = useState<MetricName>("revenue");
  const [tableSource, setTableSource] = useState<TableSource>("metrics");
  const [groupBy, setGroupBy] = useState<DimensionName>("category");
  const [granularity, setGranularity] = useState<Granularity>("month");
  const [contribution, setContribution] = useState(false);
  const [widgetTitle, setWidgetTitle] = useState("");
  const [isAdding, setIsAdding] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [fieldErrors, setFieldErrors] = useState<BuilderErrors>({});
  const [isSaving, setIsSaving] = useState(false);
  const [saveFailure, setSaveFailure] = useState<RequestFailure | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!dashboardId) return;
    setIsLoadingDetail(true);
    setDetailFailure(null);
    try {
      const detail = await getDashboard(accessToken, dashboardId);
      setTitle(detail.title);
      setDatasetId(detail.dataset_id);
      setDetailDatasetName(detail.dataset_name);
      setWidgets(draftsFromDetail(detail));
      setFieldErrors({});
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setDetailFailure(toRequestFailure(error));
      }
    } finally {
      setIsLoadingDetail(false);
    }
  }, [accessToken, dashboardId, onSessionExpired]);

  useEffect(() => {
    if (dashboardId) {
      void loadDetail();
      return;
    }
    setIsLoadingDetail(false);
    setDetailFailure(null);
    setTitle("");
    setWidgets([]);
    setDetailDatasetName("");
  }, [dashboardId, loadDetail]);

  useEffect(() => {
    if (!dashboardId && datasetId === "" && datasets.length > 0) {
      setDatasetId(datasets[0]?.id ?? "");
    }
  }, [datasetId, dashboardId, datasets]);

  function handleTypeChange(nextType: WidgetType) {
    setWidgetType(nextType);
    setContribution(false);
    if (nextType !== "table") setTableSource("metrics");
  }

  async function handleAddWidget() {
    setFormError(null);
    if (!datasetId) {
      setFormError("Choose a dataset before adding a widget.");
      return;
    }
    const selector = {
      metric,
      tableSource: widgetType === "table" ? tableSource : undefined,
      type: widgetType,
    };
    if (
      widgetType === "table" &&
      tableSource === "comparison" &&
      contribution &&
      !groupBy
    ) {
      setFormError("Contribution needs a group-by dimension.");
      return;
    }

    setIsAdding(true);
    try {
      const response = await queryMetrics(
        accessToken,
        datasetId,
        buildWidgetQuery(selector, {
          contribution:
            widgetType === "table" && tableSource === "comparison" && contribution,
          granularity,
          groupBy: widgetType === "bar" || widgetType === "table" ? groupBy : null,
        }),
      );
      if (!response.result_id) {
        setFormError("The metrics service did not return a stored result ID.");
        return;
      }
      const preview = previewFromQuery(response, selector);
      const resolvedTitle = widgetTitle.trim()
        ? widgetTitle.trim()
        : defaultWidgetTitle(widgetType, metric, selector.tableSource);
      setWidgets((current) => [
        ...current,
        {
          id: nextWidgetId(current, selector),
          metric,
          preview,
          resultId: response.result_id as string,
          tableSource: selector.tableSource,
          title: resolvedTitle,
          type: widgetType,
        },
      ]);
      setWidgetTitle("");
      setSaveMessage(null);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
        return;
      }
      if (error instanceof MissingWidgetDataError) {
        setFormError(error.message);
        return;
      }
      const failure = toRequestFailure(error);
      setFormError(`${failure.message} ${failure.nextStep}`);
    } finally {
      setIsAdding(false);
    }
  }

  async function handleSave() {
    setSaveMessage(null);
    setSaveFailure(null);
    const errors = validateBuilderDraft({ datasetId, title, widgets }, false, null);
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    setIsSaving(true);
    try {
      const spec = specFromDrafts(widgets);
      const detail = dashboardId
        ? await updateDashboard(accessToken, dashboardId, {
            spec,
            title: title.trim(),
          })
        : await createDashboard(accessToken, projectId, {
            dataset_id: datasetId,
            spec,
            title: title.trim(),
          });
      setSaveMessage(
        `Saved ${widgets.length} ${widgets.length === 1 ? "widget" : "widgets"} at ${new Intl.DateTimeFormat(
          "en-US",
          { hour: "numeric", minute: "2-digit" },
        ).format(new Date())}.`,
      );
      onSaved(detail);
    } catch (error) {
      if (isSessionError(error)) {
        onSessionExpired();
      } else {
        setSaveFailure(toRequestFailure(error));
      }
    } finally {
      setIsSaving(false);
    }
  }

  const selectedDataset = datasets.find((dataset) => dataset.id === datasetId);
  const sourceName = isEditing
    ? detailDatasetName || selectedDataset?.name || "Saved dataset"
    : selectedDataset?.name;

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-4">
        <button
          className="inline-flex w-fit items-center gap-1.5 text-[12px] text-[#717973] transition-colors hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
          onClick={onCancel}
          type="button"
        >
          <span aria-hidden="true" className="home-icon text-[16px]">
            arrow_back
          </span>
          Back to dashboards
        </button>
        <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
          <div className="max-w-2xl">
            <h1 className="font-display text-[32px] font-normal leading-10 tracking-[-0.02em] text-[#1b1c19] sm:text-[38px] sm:leading-[46px]">
              {isEditing ? "Edit dashboard" : "New dashboard"}
            </h1>
            <p className="mt-1 text-[16px] leading-[26px] text-[#4f6356]">
              Add widgets from stored metric queries, reorder them with the move controls,
              then save the canvas.
            </p>
          </div>
          {saveMessage ? (
            <p
              aria-live="polite"
              className="rounded-lg bg-[#d2e8d8] px-3 py-2 text-[12px] font-medium text-[#2f5844]"
            >
              {saveMessage}
            </p>
          ) : null}
        </div>
      </header>

      {isLoadingDetail ? (
        <BuilderSkeleton />
      ) : detailFailure ? (
        <ErrorState
          failure={detailFailure}
          onRetry={() => void loadDetail()}
          title="Dashboard unavailable"
        />
      ) : (
        <>
          <section
            aria-label="Dashboard settings"
            className="flex flex-col gap-5 rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8"
          >
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
              <div>
                <label
                  className="block text-[14px] font-semibold leading-[22px] text-[#1b1c19]"
                  htmlFor="dashboard-title"
                >
                  Dashboard title
                </label>
                <input
                  aria-describedby={
                    fieldErrors.title ? "dashboard-title-error" : undefined
                  }
                  aria-invalid={Boolean(fieldErrors.title)}
                  className="mt-1.5 w-full rounded-lg border border-[#c1c8c1] bg-white px-3.5 py-2.5 text-[14px] leading-[22px] text-[#1b1c19] outline-none transition-colors placeholder:text-[#717973] focus:border-[#47715b] focus:ring-2 focus:ring-[#47715b]/20"
                  id="dashboard-title"
                  maxLength={160}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder="Executive revenue review"
                  value={title}
                />
                {fieldErrors.title ? (
                  <p
                    className="mt-1.5 text-[12px] text-[#932a22]"
                    id="dashboard-title-error"
                    role="alert"
                  >
                    {fieldErrors.title}
                  </p>
                ) : null}
              </div>

              <div>
                {isEditing ? (
                  <span
                    className="block text-[14px] font-semibold leading-[22px] text-[#1b1c19]"
                    id="dashboard-dataset-label"
                  >
                    Source dataset
                  </span>
                ) : (
                  <label
                    className="block text-[14px] font-semibold leading-[22px] text-[#1b1c19]"
                    htmlFor="dashboard-dataset"
                  >
                    Source dataset
                  </label>
                )}
                {isEditing ? (
                  <p
                    aria-labelledby="dashboard-dataset-label"
                    className="mt-1.5 rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] px-3.5 py-2.5 text-[14px] leading-[22px] text-[#414943]"
                    id="dashboard-dataset"
                  >
                    {sourceName}
                  </p>
                ) : (
                  <select
                    aria-describedby={
                      fieldErrors.dataset ? "dashboard-dataset-error" : undefined
                    }
                    aria-invalid={Boolean(fieldErrors.dataset)}
                    className="mt-1.5 w-full rounded-lg border border-[#c1c8c1] bg-white px-3.5 py-2.5 text-[14px] leading-[22px] text-[#1b1c19] outline-none transition-colors focus:border-[#47715b] focus:ring-2 focus:ring-[#47715b]/20"
                    id="dashboard-dataset"
                    onChange={(event) => {
                      setDatasetId(event.target.value);
                      setWidgets([]);
                      setSaveMessage(null);
                    }}
                    value={datasetId}
                  >
                    <option value="">Choose a dataset</option>
                    {datasets.map((dataset) => (
                      <option key={dataset.id} value={dataset.id}>
                        {dataset.name} · {dataset.source_filename}
                      </option>
                    ))}
                  </select>
                )}
                {fieldErrors.dataset ? (
                  <p
                    className="mt-1.5 text-[12px] text-[#932a22]"
                    id="dashboard-dataset-error"
                    role="alert"
                  >
                    {fieldErrors.dataset}
                  </p>
                ) : null}
                {datasetsFailure ? (
                  <p className="mt-1.5 text-[12px] text-[#932a22]" role="alert">
                    Datasets could not be loaded.{" "}
                    <button
                      className="font-semibold underline underline-offset-4 focus:outline-none focus:ring-2 focus:ring-[#47715b]"
                      onClick={onRetryDatasets}
                      type="button"
                    >
                      Try again
                    </button>
                  </p>
                ) : null}
              </div>
            </div>
          </section>

          <section
            aria-label="Add a widget"
            className="flex flex-col gap-5 rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
                  Add a widget
                </h2>
                <p className="mt-1 text-[12px] leading-4 text-[#717973]">
                  Adding runs one stored metric query. The widget keeps the returned
                  result ID.
                </p>
              </div>
              <span
                aria-live="polite"
                className="rounded bg-[#f5f4ee] px-2 py-1 text-[12px] text-[#4f6356]"
              >
                {widgets.length} of 12 widgets
              </span>
            </div>

            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-4">
              <Field label="Widget type" htmlFor="widget-type">
                <select
                  className={selectClassName}
                  id="widget-type"
                  onChange={(event) => handleTypeChange(event.target.value as WidgetType)}
                  value={widgetType}
                >
                  {WIDGET_TYPES.map((option) => (
                    <option key={option} value={option}>
                      {widgetTypeLabel(option)}
                    </option>
                  ))}
                </select>
              </Field>

              <Field label="Metric" htmlFor="widget-metric">
                <select
                  className={selectClassName}
                  id="widget-metric"
                  onChange={(event) => setMetric(event.target.value as MetricName)}
                  value={metric}
                >
                  {METRICS.map((option) => (
                    <option key={option} value={option}>
                      {metricLabel(option)}
                    </option>
                  ))}
                </select>
              </Field>

              {widgetType === "table" ? (
                <Field label="Table content" htmlFor="widget-table-source">
                  <select
                    className={selectClassName}
                    id="widget-table-source"
                    onChange={(event) => {
                      setTableSource(event.target.value as TableSource);
                      setContribution(false);
                    }}
                    value={tableSource}
                  >
                    {TABLE_SOURCES.map((option) => (
                      <option key={option} value={option}>
                        {tableSourceLabel(option)}
                      </option>
                    ))}
                  </select>
                </Field>
              ) : null}

              {widgetType === "line" ||
              (widgetType === "table" && tableSource === "series") ? (
                <Field label="Granularity" htmlFor="widget-granularity">
                  <select
                    className={selectClassName}
                    id="widget-granularity"
                    onChange={(event) =>
                      setGranularity(event.target.value as Granularity)
                    }
                    value={granularity}
                  >
                    {GRANULARITIES.map((option) => (
                      <option key={option} value={option}>
                        {granularityLabel(option)}
                      </option>
                    ))}
                  </select>
                </Field>
              ) : null}

              {widgetType === "bar" ||
              (widgetType === "table" &&
                (tableSource === "groups" || tableSource === "comparison")) ? (
                <Field label="Group by" htmlFor="widget-group-by">
                  <select
                    className={selectClassName}
                    id="widget-group-by"
                    onChange={(event) => setGroupBy(event.target.value as DimensionName)}
                    value={groupBy}
                  >
                    {DIMENSIONS.map((option) => (
                      <option key={option} value={option}>
                        {dimensionLabel(option)}
                      </option>
                    ))}
                  </select>
                </Field>
              ) : null}

              <Field
                hint={METRIC_HINTS[metric]}
                htmlFor="widget-title"
                label="Widget title"
              >
                <input
                  aria-describedby="widget-title-hint"
                  className="w-full rounded-lg border border-[#c1c8c1] bg-white px-3.5 py-2.5 text-[14px] leading-[22px] text-[#1b1c19] outline-none transition-colors placeholder:text-[#717973] focus:border-[#47715b] focus:ring-2 focus:ring-[#47715b]/20"
                  id="widget-title"
                  maxLength={120}
                  onChange={(event) => setWidgetTitle(event.target.value)}
                  placeholder={defaultWidgetTitle(widgetType, metric, tableSource)}
                  value={widgetTitle}
                />
              </Field>
            </div>

            {widgetType === "table" && tableSource === "comparison" ? (
              <label className="flex items-start gap-2.5 text-[13px] leading-5 text-[#414943]">
                <input
                  checked={contribution}
                  className="mt-0.5 h-4 w-4 rounded border-[#c1c8c1] text-[#2f5844] focus:ring-[#47715b]"
                  onChange={(event) => setContribution(event.target.checked)}
                  type="checkbox"
                />
                Include group contribution for the previous month. Requires the group-by
                dimension above.
              </label>
            ) : null}

            {formError ? (
              <p
                className="rounded-lg border border-[#f4b8b2] bg-[#fdf0ee] p-3 text-[13px] leading-5 text-[#932a22]"
                role="alert"
              >
                {formError}
              </p>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#e3e3dd] pt-4">
              <p className="max-w-xl text-[12px] leading-4 text-[#717973]">
                Preview values come from the returned metrics payload. No value is
                computed in the browser.
              </p>
              <button
                aria-busy={isAdding}
                className="inline-flex items-center gap-2 rounded-lg bg-[#f5f4ee] px-4 py-2.5 text-[14px] font-semibold leading-[22px] text-[#1b1c19] transition-colors hover:bg-[#e9e8e2] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={isAdding || widgets.length >= 12 || !datasetId}
                onClick={() => void handleAddWidget()}
                type="button"
              >
                <span aria-hidden="true" className="home-icon text-[18px]">
                  add_circle
                </span>
                {isAdding ? "Running query…" : "Add widget"}
              </button>
            </div>
          </section>

          <section aria-label="Dashboard canvas" className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
                Canvas
              </h2>
              <span className="text-[12px] text-[#717973]">
                Use the arrow controls to reorder widgets.
              </span>
            </div>

            {fieldErrors.widgets ? (
              <p
                className="rounded-lg border border-[#f4b8b2] bg-[#fdf0ee] p-3 text-[13px] text-[#932a22]"
                role="alert"
              >
                {fieldErrors.widgets}
              </p>
            ) : null}

            {widgets.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#c1c8c1] bg-white/60 px-6 py-12 text-center">
                <h3 className="font-display text-[20px] leading-7 text-[#1b1c19]">
                  Your canvas is empty
                </h3>
                <p className="mx-auto mt-1 max-w-md text-[13px] leading-5 text-[#414943]">
                  Add a KPI card, line chart, bar chart, or table from the panel above.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                {widgets.map((widget, index) => (
                  <WidgetPreviewCard
                    index={index}
                    key={widget.id}
                    onMoveDown={() =>
                      setWidgets((current) => moveWidget(current, index, 1))
                    }
                    onMoveUp={() =>
                      setWidgets((current) => moveWidget(current, index, -1))
                    }
                    onRemove={() =>
                      setWidgets((current) =>
                        current.filter((item) => item.id !== widget.id),
                      )
                    }
                    total={widgets.length}
                    widget={widget}
                  />
                ))}
              </div>
            )}
          </section>

          {saveFailure ? (
            <div
              className="rounded-xl border border-[#f4b8b2] bg-[#fdf0ee] p-5"
              role="alert"
            >
              <p className="text-[14px] font-semibold text-[#932a22]">
                {saveFailure.message}
              </p>
              <p className="mt-1 text-[13px] leading-5 text-[#414943]">
                {saveFailure.nextStep}
              </p>
              {saveFailure.requestId ? (
                <p className="mt-2 font-mono text-[11px] text-[#717973]">
                  Request ID: {saveFailure.requestId}
                </p>
              ) : null}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e3e3dd] bg-white p-4">
            <div className="flex flex-wrap items-center gap-2 text-[12px] text-[#717973]">
              <span className="inline-flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-full bg-[#2f5844]"
                />
                {widgets.length > 0
                  ? `${widgets.length} widget${widgets.length === 1 ? "" : "s"} ready`
                  : "No widgets yet"}
              </span>
              <span aria-hidden="true">·</span>
              <span>{sourceName ?? "No dataset selected"}</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                className="rounded-lg px-4 py-2 text-[14px] leading-[22px] text-[#414943] transition-colors hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
                onClick={onCancel}
                type="button"
              >
                Cancel
              </button>
              <button
                aria-busy={isSaving}
                className="inline-flex items-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold leading-[22px] text-white shadow-sm transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={isSaving}
                onClick={() => void handleSave()}
                type="button"
              >
                <span aria-hidden="true" className="home-icon text-[18px]">
                  save
                </span>
                {isSaving ? "Saving…" : "Save dashboard"}
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Field({
  children,
  hint,
  htmlFor,
  label,
}: {
  children: React.ReactNode;
  hint?: string;
  htmlFor: string;
  label: string;
}) {
  return (
    <div>
      <label
        className="block text-[14px] font-semibold leading-[22px] text-[#1b1c19]"
        htmlFor={htmlFor}
      >
        {label}
      </label>
      <div className="mt-1.5">{children}</div>
      {hint ? (
        <p className="mt-1 text-[11px] leading-4 text-[#717973]" id={`${htmlFor}-hint`}>
          {hint}
        </p>
      ) : null}
    </div>
  );
}

const selectClassName =
  "w-full rounded-lg border border-[#c1c8c1] bg-white px-3.5 py-2.5 text-[14px] leading-[22px] text-[#1b1c19] outline-none transition-colors focus:border-[#47715b] focus:ring-2 focus:ring-[#47715b]/20";

function BuilderSkeleton() {
  return (
    <div
      aria-busy="true"
      aria-label="Loading dashboard builder"
      className="flex flex-col gap-5"
      role="status"
    >
      <div className="h-40 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
      <div className="h-64 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="h-64 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
        <div className="h-64 animate-pulse rounded-xl border border-[#e3e3dd] bg-white/70" />
      </div>
    </div>
  );
}
