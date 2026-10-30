"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useMemo, useState } from "react";

import {
  applyCleaningPreview,
  createCleaningPreview,
  type CleaningChangeSample,
  type CleaningOperation,
  type CleaningOperationSummary,
  type CleaningPreviewResponse,
  type MissingValuesOperation,
  type QuarantinedRow,
} from "@/lib/api/cleaning";
import { getRun, type IngestionRun } from "@/lib/api/datasets";
import { getColumnMapping, type ColumnMappingResponse } from "@/lib/api/mapping";

import { datasetViewHref } from "./DatasetShell";
import {
  EmptyState,
  ErrorState,
  SkeletonBlock,
  StatusChip,
  formatDate,
  formatNumber,
  formatPercent,
  formatPreviewValue,
  isSessionError,
  toRequestFailure,
  type RequestFailure,
} from "./DatasetStates";

const POLL_INTERVAL_MS = 1200;
const PARSE_ERROR_OPTIONS = [
  { value: "quarantine", label: "Quarantine unparseable rows" },
  { value: "leave", label: "Leave unparseable values unchanged" },
] as const;

export type CleaningDraft = {
  trim_whitespace: { enabled: boolean; columns: string[] };
  normalize_column_names: { enabled: boolean };
  parse_dates: {
    enabled: boolean;
    column: string;
    format: string;
    errors: "quarantine" | "leave";
  };
  parse_numbers: {
    enabled: boolean;
    column: string;
    decimal_separator: "." | ",";
    thousands_separator: "" | "." | ",";
    errors: "quarantine" | "leave";
  };
  flag_duplicates: { enabled: boolean; columns: string[] };
  flag_outliers: { enabled: boolean; columns: string[]; multiplier: number };
  missing_values: {
    enabled: boolean;
    columns: string[];
    policy: "leave" | "quarantine" | "fill_constant";
    fill_value: string;
    fill_is_number: boolean;
  };
};

export function CleaningView({
  accessToken,
  datasetId,
  onSessionExpired,
  projectId,
}: {
  accessToken: string;
  datasetId: string;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const [mapping, setMapping] = useState<ColumnMappingResponse | null>(null);
  const [draft, setDraft] = useState<CleaningDraft | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<RequestFailure | null>(null);
  const [preview, setPreview] = useState<CleaningPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<RequestFailure | null>(null);
  const [approval, setApproval] = useState(false);
  const [applying, setApplying] = useState(false);
  const [applyError, setApplyError] = useState<RequestFailure | null>(null);
  const [applyRun, setApplyRun] = useState<IngestionRun | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await getColumnMapping(accessToken, datasetId);
      setMapping(result);
      setDraft(buildInitialDraft(result));
    } catch (requestError) {
      if (isSessionError(requestError)) {
        onSessionExpired();
        return;
      }
      setError(toRequestFailure(requestError));
    } finally {
      setLoading(false);
    }
  }, [accessToken, datasetId, onSessionExpired]);

  useEffect(() => {
    void load();
  }, [load]);

  const plan = useMemo(
    () => (mapping && draft ? buildPlan(draft, mapping) : null),
    [draft, mapping],
  );

  useEffect(() => {
    if (!applyRun) return;
    if (!isPendingRun(applyRun.status)) return;
    let cancelled = false;
    const timeout = window.setTimeout(async () => {
      try {
        const next = await getRun(accessToken, applyRun.id);
        if (!cancelled) setApplyRun(next);
      } catch (requestError) {
        if (cancelled) return;
        if (isSessionError(requestError)) onSessionExpired();
        else setApplyError(toRequestFailure(requestError));
      }
    }, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(timeout);
    };
  }, [accessToken, applyRun, onSessionExpired]);

  const handlePreview = useCallback(async () => {
    if (!plan || plan.operations.length === 0) return;
    setPreviewLoading(true);
    setPreviewError(null);
    setApproval(false);
    setApplyRun(null);
    setApplyError(null);
    try {
      const result = await createCleaningPreview(accessToken, datasetId, plan);
      setPreview(result);
    } catch (requestError) {
      if (isSessionError(requestError)) {
        onSessionExpired();
        return;
      }
      setPreviewError(toRequestFailure(requestError));
    } finally {
      setPreviewLoading(false);
    }
  }, [accessToken, datasetId, onSessionExpired, plan]);

  const handleApply = useCallback(async () => {
    if (!preview) return;
    if (preview.requires_approval && !approval) return;
    setApplying(true);
    setApplyError(null);
    try {
      const result = await applyCleaningPreview(
        accessToken,
        preview.id,
        preview.requires_approval ? approval : false,
      );
      setApplyRun(result.run);
    } catch (requestError) {
      if (isSessionError(requestError)) {
        onSessionExpired();
        return;
      }
      setApplyError(toRequestFailure(requestError));
    } finally {
      setApplying(false);
    }
  }, [accessToken, approval, onSessionExpired, preview]);

  if (loading) {
    return (
      <div
        aria-busy="true"
        aria-label="Loading cleaning rules"
        className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]"
      >
        <SkeletonBlock className="h-[640px]" />
        <SkeletonBlock className="h-72" />
      </div>
    );
  }
  if (error) return <ErrorState failure={error} onRetry={() => void load()} />;
  if (!mapping || !draft) {
    return (
      <EmptyState
        icon="auto_fix_high"
        message="Cleaning needs a readable schema. Upload a dataset first."
        title="No cleaning rules available"
      />
    );
  }

  return (
    <CleaningContent
      applyError={applyError}
      applyRun={applyRun}
      applying={applying}
      approval={approval}
      draft={draft}
      mapping={mapping}
      onApply={() => void handleApply()}
      onApprovalChange={setApproval}
      onDraftChange={setDraft}
      onPreview={() => void handlePreview()}
      plan={plan}
      preview={preview}
      previewError={previewError}
      previewLoading={previewLoading}
      projectId={projectId}
      datasetId={datasetId}
    />
  );
}

export function CleaningContent({
  applyError,
  applyRun,
  applying,
  approval,
  datasetId,
  draft,
  mapping,
  onApply,
  onApprovalChange,
  onDraftChange,
  onPreview,
  plan,
  preview,
  previewError,
  previewLoading,
  projectId,
}: {
  applyError: RequestFailure | null;
  applyRun: IngestionRun | null;
  applying: boolean;
  approval: boolean;
  datasetId: string;
  draft: CleaningDraft;
  mapping: ColumnMappingResponse;
  onApply: () => void;
  onApprovalChange: (approved: boolean) => void;
  onDraftChange: (draft: CleaningDraft) => void;
  onPreview: () => void;
  plan: { operations: CleaningOperation[]; key_columns: string[] } | null;
  preview: CleaningPreviewResponse | null;
  previewError: RequestFailure | null;
  previewLoading: boolean;
  projectId: string;
}) {
  const operationCount = plan?.operations.length ?? 0;
  const mappingConfirmed = Boolean(mapping.confirmed_at);
  const versionsHref = datasetViewHref(projectId, datasetId, "versions");
  const columnsHref = datasetViewHref(projectId, datasetId, "columns");

  return (
    <main className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="flex min-w-0 flex-col gap-6">
        <section className="overflow-hidden rounded-xl border border-[#e3e3dd] bg-white shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#e3e3dd] px-5 py-5 sm:px-6">
            <div>
              <h2 className="font-display text-[24px] leading-8 text-[#1b1c19]">
                Build a cleaning plan
              </h2>
              <p className="mt-1 max-w-xl text-[13px] leading-6 text-[#414943]">
                Every rule is deterministic and previewed first. Nothing is written until
                you review the preview and apply it.
              </p>
            </div>
            <button
              className="rounded-lg border border-[#c1c8c1] bg-white px-3.5 py-2 text-[12px] font-semibold text-[#1b1c19] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
              onClick={() =>
                onDraftChange({
                  ...draft,
                  trim_whitespace: { enabled: true, columns: textColumns(mapping) },
                  flag_duplicates: { enabled: true, columns: allColumns(mapping) },
                  flag_outliers: {
                    enabled: true,
                    columns: numericColumns(mapping),
                    multiplier: 1.5,
                  },
                })
              }
              type="button"
            >
              Select common checks
            </button>
          </div>

          {!mappingConfirmed ? (
            <div className="border-b border-[#e3e3dd] bg-[#fdf0ee]/60 px-5 py-3 text-[12px] text-[#932a22] sm:px-6">
              No mapping is confirmed yet. Cleaning still runs on the source columns, but
              confirm a mapping to protect key columns and unlock KPI analysis.{" "}
              <Link
                className="font-semibold underline underline-offset-2"
                href={columnsHref}
              >
                Review columns
              </Link>
            </div>
          ) : null}

          <div className="divide-y divide-[#e3e3dd]">
            <OperationRow
              checked={draft.trim_whitespace.enabled}
              description="Remove leading and trailing spaces from selected text columns."
              label="Trim whitespace"
              meta="Deterministic · text columns"
              onCheckedChange={(enabled) =>
                update(draft, onDraftChange, {
                  trim_whitespace: { ...draft.trim_whitespace, enabled },
                })
              }
            >
              <ColumnPicker
                columns={mapping.columns}
                onChange={(columns) =>
                  update(draft, onDraftChange, {
                    trim_whitespace: { ...draft.trim_whitespace, columns },
                  })
                }
                selected={draft.trim_whitespace.columns}
              />
            </OperationRow>

            <OperationRow
              checked={draft.normalize_column_names.enabled}
              description="Convert headers to stable snake_case names. A collision stops the preview."
              label="Normalize column names"
              meta="Deterministic · header names"
              onCheckedChange={(enabled) =>
                update(draft, onDraftChange, {
                  normalize_column_names: { enabled },
                })
              }
            />

            <OperationRow
              checked={draft.parse_dates.enabled}
              description="Parse one date column with an explicit strptime format. No format is guessed."
              label="Parse dates"
              meta="Deterministic · explicit format"
              onCheckedChange={(enabled) =>
                update(draft, onDraftChange, {
                  parse_dates: { ...draft.parse_dates, enabled },
                })
              }
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                  Date column
                  <select
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        parse_dates: { ...draft.parse_dates, column: event.target.value },
                      })
                    }
                    value={draft.parse_dates.column}
                  >
                    <option value="">Select a column</option>
                    {mapping.columns.map((column) => (
                      <option key={column.name} value={column.name}>
                        {column.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                  strptime format
                  <input
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 font-mono text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        parse_dates: { ...draft.parse_dates, format: event.target.value },
                      })
                    }
                    placeholder="%Y-%m-%d"
                    value={draft.parse_dates.format}
                  />
                </label>
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943] sm:col-span-2">
                  When parsing fails
                  <select
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        parse_dates: {
                          ...draft.parse_dates,
                          errors: event.target.value as "quarantine" | "leave",
                        },
                      })
                    }
                    value={draft.parse_dates.errors}
                  >
                    {PARSE_ERROR_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </OperationRow>

            <OperationRow
              checked={draft.parse_numbers.enabled}
              description="Parse one numeric column with explicit decimal and thousands separators."
              label="Parse numbers"
              meta="Deterministic · explicit separators"
              onCheckedChange={(enabled) =>
                update(draft, onDraftChange, {
                  parse_numbers: { ...draft.parse_numbers, enabled },
                })
              }
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                  Numeric column
                  <select
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        parse_numbers: {
                          ...draft.parse_numbers,
                          column: event.target.value,
                        },
                      })
                    }
                    value={draft.parse_numbers.column}
                  >
                    <option value="">Select a column</option>
                    {mapping.columns.map((column) => (
                      <option key={column.name} value={column.name}>
                        {column.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                  Decimal separator
                  <select
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        parse_numbers: {
                          ...draft.parse_numbers,
                          decimal_separator: event.target.value as "." | ",",
                        },
                      })
                    }
                    value={draft.parse_numbers.decimal_separator}
                  >
                    <option value=".">Period (1,234.56)</option>
                    <option value=",">Comma (1.234,56)</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                  Thousands separator
                  <select
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        parse_numbers: {
                          ...draft.parse_numbers,
                          thousands_separator: event.target.value as "" | "." | ",",
                        },
                      })
                    }
                    value={draft.parse_numbers.thousands_separator}
                  >
                    <option value="">None</option>
                    <option value=",">Comma</option>
                    <option value=".">Period</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                  When parsing fails
                  <select
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        parse_numbers: {
                          ...draft.parse_numbers,
                          errors: event.target.value as "quarantine" | "leave",
                        },
                      })
                    }
                    value={draft.parse_numbers.errors}
                  >
                    {PARSE_ERROR_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {draft.parse_numbers.thousands_separator ===
              draft.parse_numbers.decimal_separator ? (
                <p className="mt-2 text-[12px] text-[#932a22]">
                  Decimal and thousands separators must differ.
                </p>
              ) : null}
            </OperationRow>

            <OperationRow
              checked={draft.flag_duplicates.enabled}
              description="Mark repeated rows for review. Duplicate rows are never deleted."
              label="Flag duplicate rows"
              meta="Observation only · no deletion"
              onCheckedChange={(enabled) =>
                update(draft, onDraftChange, {
                  flag_duplicates: { ...draft.flag_duplicates, enabled },
                })
              }
            >
              <ColumnPicker
                columns={mapping.columns}
                onChange={(columns) =>
                  update(draft, onDraftChange, {
                    flag_duplicates: { ...draft.flag_duplicates, columns },
                  })
                }
                selected={draft.flag_duplicates.columns}
              />
            </OperationRow>

            <OperationRow
              checked={draft.flag_outliers.enabled}
              description="Mark IQR outliers for review. Outliers are never removed automatically."
              label="Flag outliers"
              meta="Observation only · no deletion"
              onCheckedChange={(enabled) =>
                update(draft, onDraftChange, {
                  flag_outliers: { ...draft.flag_outliers, enabled },
                })
              }
            >
              <ColumnPicker
                columns={mapping.columns}
                onChange={(columns) =>
                  update(draft, onDraftChange, {
                    flag_outliers: { ...draft.flag_outliers, columns },
                  })
                }
                selected={draft.flag_outliers.columns}
              />
              <label className="mt-3 flex items-center gap-2 text-[12px] text-[#414943]">
                IQR multiplier
                <input
                  className="w-20 rounded-lg border border-[#c1c8c1] bg-white px-2.5 py-1.5 text-[13px] text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                  max={100}
                  min={0.1}
                  onChange={(event) =>
                    update(draft, onDraftChange, {
                      flag_outliers: {
                        ...draft.flag_outliers,
                        multiplier: Number(event.target.value) || 1.5,
                      },
                    })
                  }
                  step={0.1}
                  type="number"
                  value={draft.flag_outliers.multiplier}
                />
              </label>
            </OperationRow>

            <OperationRow
              checked={draft.missing_values.enabled}
              description="Choose an explicit policy. Filling a protected key column always needs approval."
              label="Missing values"
              meta="Explicit policy · no silent fill"
              onCheckedChange={(enabled) =>
                update(draft, onDraftChange, {
                  missing_values: { ...draft.missing_values, enabled },
                })
              }
            >
              <ColumnPicker
                columns={mapping.columns}
                onChange={(columns) =>
                  update(draft, onDraftChange, {
                    missing_values: { ...draft.missing_values, columns },
                  })
                }
                selected={draft.missing_values.columns}
              />
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                  Policy
                  <select
                    className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                    onChange={(event) =>
                      update(draft, onDraftChange, {
                        missing_values: {
                          ...draft.missing_values,
                          policy: event.target.value as MissingValuesOperation["policy"],
                        },
                      })
                    }
                    value={draft.missing_values.policy}
                  >
                    <option value="leave">Leave missing values</option>
                    <option value="quarantine">Quarantine affected rows</option>
                    <option value="fill_constant">Fill with a constant</option>
                  </select>
                </label>
                {draft.missing_values.policy === "fill_constant" ? (
                  <label className="flex flex-col gap-1.5 text-[12px] font-medium text-[#414943]">
                    Fill value
                    <input
                      className="rounded-lg border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] font-normal text-[#1b1c19] focus:border-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b]/20"
                      onChange={(event) =>
                        update(draft, onDraftChange, {
                          missing_values: {
                            ...draft.missing_values,
                            fill_value: event.target.value,
                          },
                        })
                      }
                      value={draft.missing_values.fill_value}
                    />
                    <span className="flex items-center gap-2 font-normal text-[#414943]">
                      <input
                        checked={draft.missing_values.fill_is_number}
                        className="h-4 w-4 rounded border-[#637067] accent-[#47715b]"
                        onChange={(event) =>
                          update(draft, onDraftChange, {
                            missing_values: {
                              ...draft.missing_values,
                              fill_is_number: event.target.checked,
                            },
                          })
                        }
                        type="checkbox"
                      />
                      Treat as a number
                    </span>
                  </label>
                ) : null}
              </div>
            </OperationRow>
          </div>

          <div className="flex flex-col gap-3 border-t border-[#e3e3dd] bg-[#f5f4ee]/40 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <span className="text-[12px] text-[#414943]">
              {plan === null
                ? "Complete the enabled rule parameters before previewing."
                : operationCount === 0
                  ? "Select at least one rule to preview."
                  : `${operationCount} rule${operationCount === 1 ? "" : "s"} ready to preview.`}
            </span>
            <button
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
              disabled={previewLoading || operationCount === 0}
              onClick={onPreview}
              type="button"
            >
              <span aria-hidden="true" className="home-icon text-[18px]">
                {previewLoading ? "progress_activity" : "compare_arrows"}
              </span>
              {previewLoading ? "Calculating preview…" : "Preview changes"}
            </button>
          </div>
        </section>

        {previewError ? (
          <ErrorState
            failure={previewError}
            onRetry={onPreview}
            title="Preview could not be calculated"
          />
        ) : null}
        {preview ? <PreviewPanel preview={preview} /> : null}
      </div>

      <aside className="flex flex-col gap-4 lg:sticky lg:top-24">
        <SummaryPanel
          applyError={applyError}
          applyRun={applyRun}
          applying={applying}
          approval={approval}
          onApply={onApply}
          onApprovalChange={onApprovalChange}
          preview={preview}
          versionsHref={versionsHref}
        />
        <section className="rounded-xl bg-[#f5f4ee]/70 p-4 text-[12px] leading-5 text-[#414943]">
          <p className="flex items-center gap-2 font-semibold text-[#1b1c19]">
            <span aria-hidden="true" className="home-icon text-[18px] text-[#2f5844]">
              verified_user
            </span>
            Lineage guarantee
          </p>
          <p className="mt-2">
            Applying a preview creates a new immutable Parquet version. The raw upload
            stays byte-for-byte unchanged and remains available in Versions.
          </p>
        </section>
      </aside>
    </main>
  );
}

function OperationRow({
  checked,
  children,
  description,
  label,
  meta,
  onCheckedChange,
}: {
  checked: boolean;
  children?: React.ReactNode;
  description: string;
  label: string;
  meta: string;
  onCheckedChange: (checked: boolean) => void;
}) {
  return (
    <div className={`px-5 py-4 sm:px-6 ${checked ? "bg-[#f5f4ee]/30" : ""}`}>
      <label className="flex cursor-pointer items-start gap-3">
        <input
          checked={checked}
          className="mt-1 h-4 w-4 shrink-0 rounded border-[#637067] accent-[#47715b]"
          onChange={(event) => onCheckedChange(event.target.checked)}
          type="checkbox"
        />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-[14px] font-semibold text-[#1b1c19]">{label}</span>
            <StatusChip tone="muted">{meta}</StatusChip>
          </span>
          <span className="mt-1 block text-[12px] leading-5 text-[#414943]">
            {description}
          </span>
        </span>
      </label>
      {checked && children ? <div className="mt-3 pl-7">{children}</div> : null}
    </div>
  );
}

function ColumnPicker({
  columns,
  onChange,
  selected,
}: {
  columns: ColumnMappingResponse["columns"];
  onChange: (columns: string[]) => void;
  selected: string[];
}) {
  return (
    <details className="rounded-lg border border-[#e3e3dd] bg-white">
      <summary className="cursor-pointer px-3 py-2 text-[12px] font-medium text-[#414943]">
        {selected.length === 0
          ? "Choose columns"
          : `${selected.length} column${selected.length === 1 ? "" : "s"} selected`}
      </summary>
      <div className="grid max-h-56 grid-cols-1 gap-1 overflow-y-auto border-t border-[#e3e3dd] p-2 sm:grid-cols-2">
        {columns.map((column) => {
          const checked = selected.includes(column.name);
          return (
            <label
              className="flex items-center gap-2 rounded px-2 py-1.5 text-[12px] text-[#414943] hover:bg-[#f5f4ee]"
              key={column.name}
            >
              <input
                checked={checked}
                className="h-4 w-4 rounded border-[#637067] accent-[#47715b]"
                onChange={(event) =>
                  onChange(
                    event.target.checked
                      ? [...selected, column.name]
                      : selected.filter((name) => name !== column.name),
                  )
                }
                type="checkbox"
              />
              <span className="truncate font-mono">{column.name}</span>
              {column.inferred_type ? (
                <span className="ml-auto text-[10px] text-[#717973]">
                  {column.inferred_type}
                </span>
              ) : null}
            </label>
          );
        })}
      </div>
    </details>
  );
}

function PreviewPanel({ preview }: { preview: CleaningPreviewResponse }) {
  const summary = preview.summary;
  return (
    <section
      aria-label="Cleaning preview"
      className="overflow-hidden rounded-xl border border-[#e3e3dd] bg-white shadow-[0_1px_3px_rgba(20,32,25,0.04)]"
    >
      <div className="border-b border-[#e3e3dd] bg-[#f5f4ee]/60 px-5 py-4 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
              Preview: exactly what will change
            </h2>
            <p className="mt-1 text-[12px] text-[#717973]">
              Source version {preview.source_version} · Preview {shortId(preview.id)} ·{" "}
              {formatDate(preview.created_at)}
            </p>
          </div>
          <StatusChip tone={preview.requires_approval ? "warning" : "positive"}>
            {preview.requires_approval ? "Approval required" : "No high-impact changes"}
          </StatusChip>
        </div>
      </div>

      <div className="grid grid-cols-2 divide-x divide-[#e3e3dd] border-b border-[#e3e3dd] sm:grid-cols-4">
        <Metric label="Rows before" value={formatNumber(summary.row_count_before)} />
        <Metric label="Rows after" value={formatNumber(summary.row_count_after)} />
        <Metric
          label="Columns after"
          value={formatNumber(summary.column_names_after.length)}
        />
        <Metric
          label="Quarantined rows"
          value={formatNumber(summary.quarantined_row_count)}
        />
      </div>

      <div className="divide-y divide-[#e3e3dd]">
        {summary.operations.map((operation, index) => (
          <OperationSummaryRow
            index={index + 1}
            key={`${operation.operation}-${index}`}
            operation={operation}
          />
        ))}
      </div>

      {summary.quarantined_rows.length > 0 ? (
        <QuarantineTable
          rows={summary.quarantined_rows}
          total={summary.quarantined_row_count}
        />
      ) : null}
    </section>
  );
}

function OperationSummaryRow({
  index,
  operation,
}: {
  index: number;
  operation: CleaningOperationSummary;
}) {
  return (
    <div className="px-5 py-4 sm:px-6">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-start gap-2.5">
          <span className="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#e9e8e2] text-[11px] font-semibold text-[#414943]">
            {index}
          </span>
          <div>
            <p className="text-[14px] font-semibold text-[#1b1c19]">
              {operationLabel(operation.operation)}
            </p>
            <p className="mt-0.5 text-[12px] text-[#717973]">
              {formatNumber(operation.affected_rows)} rows ·{" "}
              {formatNumber(operation.affected_cells)} cells ·{" "}
              {formatPercent(operation.affected_row_percent)} of rows
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {operation.samples.length > 0 ? (
            <StatusChip tone="neutral">
              {operation.samples.length} sample{operation.samples.length === 1 ? "" : "s"}
            </StatusChip>
          ) : null}
          {operation.requires_approval ? (
            <StatusChip tone="warning">Needs approval</StatusChip>
          ) : (
            <StatusChip tone="positive">Low impact</StatusChip>
          )}
        </div>
      </div>

      <div className="mt-3 flex flex-col gap-2 pl-8 text-[12px] leading-5 text-[#414943]">
        <OperationDetails operation={operation} />
        {operation.anomaly_labels.length > 0 ? (
          <p className="text-[#717973]">
            Observations: {operation.anomaly_labels.map(anomalyLabel).join(" · ")}
          </p>
        ) : null}
      </div>

      {operation.samples.length > 0 ? <SamplesTable samples={operation.samples} /> : null}
    </div>
  );
}

function OperationDetails({ operation }: { operation: CleaningOperationSummary }) {
  const details = operation.details;
  const parts: string[] = [];

  if (typeof details.renamed_columns === "object" && details.renamed_columns) {
    const renamed = Object.entries(details.renamed_columns as Record<string, string>);
    if (renamed.length > 0) {
      parts.push(
        `Renamed: ${renamed.map(([before, after]) => `${before} → ${after}`).join(", ")}.`,
      );
    }
  }
  if (typeof details.parse_failure_count === "number") {
    parts.push(`${formatNumber(details.parse_failure_count)} values failed to parse.`);
  }
  if (typeof details.duplicate_row_count === "number") {
    parts.push(
      `${formatNumber(details.duplicate_row_count)} duplicate rows across ${formatNumber(
        Number(details.duplicate_group_count ?? 0),
      )} groups.`,
    );
  }
  if (typeof details.outliers_by_column === "object" && details.outliers_by_column) {
    const outliers = Object.entries(
      details.outliers_by_column as Record<
        string,
        { count: number; lower_bound: number; upper_bound: number }
      >,
    );
    for (const [column, value] of outliers) {
      parts.push(
        `${column}: ${formatNumber(value.count)} outside ${formatNumber(
          value.lower_bound,
        )} – ${formatNumber(value.upper_bound)}.`,
      );
    }
  }
  if (typeof details.missing_counts === "object" && details.missing_counts) {
    const counts = Object.entries(details.missing_counts as Record<string, number>);
    parts.push(
      `Missing values: ${counts
        .map(([column, count]) => `${column} ${formatNumber(count)}`)
        .join(", ")}.`,
    );
  }
  if ("fill_value" in details) {
    parts.push(`Fill value: ${formatPreviewValue(details.fill_value)}.`);
  }
  if (parts.length === 0) {
    parts.push("No value-level changes were required for this rule.");
  }

  return (
    <>
      {parts.map((part) => (
        <p key={part}>{part}</p>
      ))}
    </>
  );
}

function SamplesTable({ samples }: { samples: CleaningChangeSample[] }) {
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-[#e3e3dd]">
      <table className="w-full min-w-[480px] text-left text-[12px]">
        <thead className="border-b border-[#e3e3dd] bg-[#f5f4ee] text-[10px] uppercase tracking-[0.08em] text-[#717973]">
          <tr>
            <th className="px-3 py-2 font-medium" scope="col">
              Row
            </th>
            <th className="px-3 py-2 font-medium" scope="col">
              Column
            </th>
            <th className="px-3 py-2 font-medium" scope="col">
              Before
            </th>
            <th className="px-3 py-2 font-medium" scope="col">
              After
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#e3e3dd]/70">
          {samples.map((sample, index) => (
            <tr key={`${sample.column}-${sample.source_row_number ?? "column"}-${index}`}>
              <td className="px-3 py-2 font-mono text-[#717973]">
                {sample.source_row_number ?? "—"}
              </td>
              <td className="px-3 py-2 font-mono text-[#414943]">{sample.column}</td>
              <td className="max-w-[220px] truncate px-3 py-2 text-[#932a22]">
                {truncate(formatPreviewValue(sample.before))}
              </td>
              <td className="max-w-[220px] truncate px-3 py-2 text-[#2f5844]">
                {truncate(formatPreviewValue(sample.after))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function QuarantineTable({ rows, total }: { rows: QuarantinedRow[]; total: number }) {
  return (
    <div className="bg-[#fdf0ee]/40 px-5 py-4 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-[13px] font-semibold text-[#932a22]">
          <span aria-hidden="true" className="home-icon text-[18px]">
            shield
          </span>
          Quarantined rows
        </p>
        <span className="text-[12px] text-[#717973]">
          Showing {formatNumber(Math.min(rows.length, 10))} of {formatNumber(total)}
        </span>
      </div>
      <p className="mt-1 text-[12px] leading-5 text-[#414943]">
        These rows are excluded from the cleaned version with a safe reason. They remain
        in the immutable raw source, never deleted.
      </p>
      <div className="mt-3 overflow-x-auto rounded-lg border border-[#fadcd9]">
        <table className="w-full min-w-[560px] text-left text-[12px]">
          <thead className="border-b border-[#fadcd9] bg-white/70 text-[10px] uppercase tracking-[0.08em] text-[#717973]">
            <tr>
              <th className="px-3 py-2 font-medium" scope="col">
                Source row
              </th>
              <th className="px-3 py-2 font-medium" scope="col">
                Rule
              </th>
              <th className="px-3 py-2 font-medium" scope="col">
                Reason
              </th>
              <th className="px-3 py-2 font-medium" scope="col">
                Values
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#fadcd9]/70">
            {rows.slice(0, 10).map((row) => (
              <tr key={`${row.source_row_number}-${row.operation}`}>
                <td className="px-3 py-2 font-mono text-[#717973]">
                  {row.source_row_number}
                </td>
                <td className="px-3 py-2 text-[#414943]">
                  {operationLabel(row.operation)}
                </td>
                <td className="px-3 py-2 text-[#414943]">{reasonLabel(row.reason)}</td>
                <td className="max-w-[280px] truncate px-3 py-2 font-mono text-[#717973]">
                  {truncate(formatPreviewValue(row.values))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SummaryPanel({
  applyError,
  applyRun,
  applying,
  approval,
  onApply,
  onApprovalChange,
  preview,
  versionsHref,
}: {
  applyError: RequestFailure | null;
  applyRun: IngestionRun | null;
  applying: boolean;
  approval: boolean;
  onApply: () => void;
  onApprovalChange: (approved: boolean) => void;
  preview: CleaningPreviewResponse | null;
  versionsHref: string;
}) {
  if (!preview) {
    return (
      <section className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
        <h2 className="font-display text-[20px] leading-7 text-[#1b1c19]">
          Preview before apply
        </h2>
        <ol className="mt-4 flex flex-col gap-3 text-[12px] leading-5 text-[#414943]">
          <Step number={1} title="Select rules">
            Choose only the transformations you need. Every parameter is explicit.
          </Step>
          <Step number={2} title="Inspect the evidence">
            Review counts, before/after samples, and quarantined rows.
          </Step>
          <Step number={3} title="Approve and apply">
            High-impact rules require an explicit approval. Apply creates a new version.
          </Step>
        </ol>
      </section>
    );
  }

  const succeeded = applyRun?.status === "succeeded";
  const failed = applyRun?.status === "failed" || applyRun?.status === "interrupted";

  return (
    <section className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-display text-[20px] leading-7 text-[#1b1c19]">
          Apply preview
        </h2>
        <StatusChip tone="muted">Step 3</StatusChip>
      </div>

      <dl className="mt-4 flex flex-col gap-2 text-[12px]">
        <div className="flex items-center justify-between gap-3">
          <dt className="text-[#717973]">Rows removed</dt>
          <dd className="font-semibold tabular-nums text-[#1b1c19]">
            {formatNumber(
              Math.max(
                preview.summary.row_count_before - preview.summary.row_count_after,
                0,
              ),
            )}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-3">
          <dt className="text-[#717973]">Operations</dt>
          <dd className="font-semibold tabular-nums text-[#1b1c19]">
            {formatNumber(preview.summary.operations.length)}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-3">
          <dt className="text-[#717973]">High-impact rules</dt>
          <dd className="font-semibold tabular-nums text-[#1b1c19]">
            {formatNumber(
              preview.summary.operations.filter(
                (operation) => operation.requires_approval,
              ).length,
            )}
          </dd>
        </div>
      </dl>

      {preview.requires_approval ? (
        <label className="mt-4 flex cursor-pointer items-start gap-2 rounded-lg bg-[#fdf0ee] p-3 text-[12px] leading-5 text-[#932a22]">
          <input
            checked={approval}
            className="mt-0.5 h-4 w-4 shrink-0 rounded border-[#b44237] accent-[#b44237]"
            onChange={(event) => onApprovalChange(event.target.checked)}
            type="checkbox"
          />
          <span>
            I reviewed the preview and approve these high-impact changes. Raw data stays
            unchanged; a new version will be created.
          </span>
        </label>
      ) : (
        <p className="mt-4 rounded-lg bg-[#d2e8d8]/50 p-3 text-[12px] leading-5 text-[#2f5844]">
          No operation crosses the high-impact threshold. Applying still creates a new
          immutable version.
        </p>
      )}

      {applyError ? (
        <p className="mt-3 text-[12px] leading-5 text-[#932a22]" role="alert">
          {applyError.message} {applyError.nextStep}
          {applyError.requestId ? (
            <span className="block font-mono text-[11px]">
              Request ID: {applyError.requestId}
            </span>
          ) : null}
        </p>
      ) : null}

      {applyRun ? (
        <div
          aria-live="polite"
          className="mt-4 rounded-lg border border-[#e3e3dd] p-3 text-[12px]"
        >
          <p className="flex items-center justify-between gap-2">
            <span className="font-semibold text-[#1b1c19]">Cleaning run</span>
            <StatusChip tone={succeeded ? "positive" : failed ? "warning" : "neutral"}>
              {applyRun.status}
            </StatusChip>
          </p>
          <p className="mt-1 font-mono text-[10px] text-[#717973]">{applyRun.id}</p>
          {succeeded ? (
            <p className="mt-2 text-[#2f5844]">
              A new cleaned version is available.{" "}
              <Link
                className="font-semibold underline underline-offset-2"
                href={versionsHref}
              >
                View versions
              </Link>
            </p>
          ) : null}
          {failed ? (
            <p className="mt-2 text-[#932a22]">
              {applyRun.status === "interrupted"
                ? "The run was interrupted before a version was written."
                : `The run failed${applyRun.error_code ? ` (${applyRun.error_code})` : ""}.`}{" "}
              The raw source is unchanged.
            </p>
          ) : null}
        </div>
      ) : null}

      <button
        className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
        disabled={
          applying ||
          (preview.requires_approval && !approval) ||
          isPendingRun(applyRun?.status) ||
          succeeded
        }
        onClick={onApply}
        type="button"
      >
        <span aria-hidden="true" className="home-icon text-[18px]">
          {applying ? "progress_activity" : "done_all"}
        </span>
        {applying ? "Starting apply…" : succeeded ? "Applied" : "Apply selected changes"}
      </button>
      <p className="mt-2 text-center text-[11px] text-[#717973]">
        Raw version stays immutable · New version is linked to this preview
      </p>
    </section>
  );
}

function Step({
  children,
  number,
  title,
}: {
  children: React.ReactNode;
  number: number;
  title: string;
}) {
  return (
    <li className="flex gap-2.5">
      <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#e9e8e2] text-[10px] font-semibold text-[#414943]">
        {number}
      </span>
      <span>
        <span className="font-semibold text-[#1b1c19]">{title}.</span> {children}
      </span>
    </li>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="px-4 py-3">
      <p className="text-[10px] uppercase tracking-[0.08em] text-[#717973]">{label}</p>
      <p className="mt-1 font-display text-[22px] leading-7 tabular-nums text-[#1b1c19]">
        {value}
      </p>
    </div>
  );
}

function buildInitialDraft(mapping: ColumnMappingResponse): CleaningDraft {
  const all = allColumns(mapping);
  const text = textColumns(mapping);
  const numeric = numericColumns(mapping);
  const confirmed = mapping.confirmed_mapping;
  return {
    trim_whitespace: { enabled: false, columns: text },
    normalize_column_names: { enabled: false },
    parse_dates: {
      enabled: false,
      column: confirmed.date ?? firstColumnOfType(mapping, "date") ?? "",
      format: "%Y-%m-%d",
      errors: "quarantine",
    },
    parse_numbers: {
      enabled: false,
      column: confirmed.revenue ?? numeric[0] ?? "",
      decimal_separator: ".",
      thousands_separator: ",",
      errors: "quarantine",
    },
    flag_duplicates: { enabled: false, columns: all },
    flag_outliers: { enabled: false, columns: numeric, multiplier: 1.5 },
    missing_values: {
      enabled: false,
      columns: confirmed.order_id ? [confirmed.order_id] : [],
      policy: "leave",
      fill_value: "",
      fill_is_number: false,
    },
  };
}

function buildPlan(
  draft: CleaningDraft,
  mapping: ColumnMappingResponse,
): { operations: CleaningOperation[]; key_columns: string[] } | null {
  const operations: CleaningOperation[] = [];
  if (draft.trim_whitespace.enabled && draft.trim_whitespace.columns.length > 0) {
    operations.push({
      operation: "trim_whitespace",
      columns: draft.trim_whitespace.columns,
    });
  }
  if (draft.normalize_column_names.enabled) {
    operations.push({ operation: "normalize_column_names" });
  }
  if (
    draft.parse_dates.enabled &&
    draft.parse_dates.column &&
    draft.parse_dates.format.trim()
  ) {
    operations.push({
      operation: "parse_dates",
      column: draft.parse_dates.column,
      format: draft.parse_dates.format,
      errors: draft.parse_dates.errors,
    });
  }
  if (
    draft.parse_numbers.enabled &&
    draft.parse_numbers.column &&
    draft.parse_numbers.thousands_separator !== draft.parse_numbers.decimal_separator
  ) {
    operations.push({
      operation: "parse_numbers",
      column: draft.parse_numbers.column,
      decimal_separator: draft.parse_numbers.decimal_separator,
      thousands_separator: draft.parse_numbers.thousands_separator || null,
      errors: draft.parse_numbers.errors,
    });
  }
  if (draft.flag_duplicates.enabled && draft.flag_duplicates.columns.length > 0) {
    operations.push({
      operation: "flag_duplicates",
      columns: draft.flag_duplicates.columns,
    });
  }
  if (draft.flag_outliers.enabled && draft.flag_outliers.columns.length > 0) {
    operations.push({
      operation: "flag_outliers",
      columns: draft.flag_outliers.columns,
      multiplier: draft.flag_outliers.multiplier,
    });
  }
  if (draft.missing_values.enabled && draft.missing_values.columns.length > 0) {
    const operation: MissingValuesOperation = {
      operation: "missing_values",
      columns: draft.missing_values.columns,
      policy: draft.missing_values.policy,
    };
    if (draft.missing_values.policy === "fill_constant") {
      if (draft.missing_values.fill_value === "") return null;
      operation.fill_value = draft.missing_values.fill_is_number
        ? Number(draft.missing_values.fill_value)
        : draft.missing_values.fill_value;
      if (
        draft.missing_values.fill_is_number &&
        Number.isNaN(operation.fill_value as number)
      ) {
        return null;
      }
    }
    operations.push(operation);
  }

  const keyColumns = [mapping.confirmed_mapping.order_id, mapping.confirmed_mapping.date]
    .filter((column): column is string => Boolean(column))
    .filter((column, index, all) => all.indexOf(column) === index);
  return { operations, key_columns: keyColumns };
}

function allColumns(mapping: ColumnMappingResponse): string[] {
  return mapping.columns.map((column) => column.name);
}

function textColumns(mapping: ColumnMappingResponse): string[] {
  return mapping.columns
    .filter(
      (column) =>
        !["number", "integer", "date", "boolean"].includes(column.inferred_type ?? ""),
    )
    .map((column) => column.name);
}

function numericColumns(mapping: ColumnMappingResponse): string[] {
  const mapped = [
    mapping.confirmed_mapping.revenue,
    mapping.confirmed_mapping.quantity,
    mapping.confirmed_mapping.unit_price,
  ].filter((value): value is string => Boolean(value));
  const inferred = mapping.columns
    .filter((column) => ["number", "integer"].includes(column.inferred_type ?? ""))
    .map((column) => column.name);
  return Array.from(new Set([...mapped, ...inferred]));
}

function firstColumnOfType(
  mapping: ColumnMappingResponse,
  inferredType: string,
): string | undefined {
  return mapping.columns.find((column) => column.inferred_type === inferredType)?.name;
}

function update(
  draft: CleaningDraft,
  onDraftChange: (draft: CleaningDraft) => void,
  patch: Partial<CleaningDraft>,
): void {
  onDraftChange({ ...draft, ...patch });
}

function isPendingRun(status: IngestionRun["status"] | undefined): boolean {
  return status === "queued" || status === "running";
}

function operationLabel(operation: string): string {
  const labels: Record<string, string> = {
    trim_whitespace: "Trim whitespace",
    normalize_column_names: "Normalize column names",
    parse_dates: "Parse dates",
    parse_numbers: "Parse numbers",
    flag_duplicates: "Flag duplicate rows",
    flag_outliers: "Flag outliers",
    missing_values: "Missing values",
  };
  return labels[operation] ?? operation.replaceAll("_", " ");
}

function anomalyLabel(label: string): string {
  const labels: Record<string, string> = {
    date_parse_failures_detected: "date parse failures detected",
    number_parse_failures_detected: "number parse failures detected",
    duplicate_rows_detected: "duplicate rows detected",
    outlier_values_detected: "outlier values detected",
    missing_values_detected: "missing values detected",
    missing_values_filled: "missing values filled",
  };
  return labels[label] ?? label.replaceAll("_", " ");
}

function reasonLabel(reason: string): string {
  const labels: Record<string, string> = {
    date_parse_failed: "Date parse failed",
    number_parse_failed: "Number parse failed",
    missing_value: "Missing value",
  };
  return labels[reason] ?? reason.replaceAll("_", " ");
}

function shortId(value: string): string {
  return value.length > 8 ? value.slice(0, 8) : value;
}

function truncate(value: string, length = 140): string {
  return value.length > length ? `${value.slice(0, length)}…` : value;
}
