"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";

import {
  getDatasetValidation,
  type DatasetValidationResponse,
  type ValidationCheck,
} from "@/lib/api/validation";

import { datasetViewHref } from "./DatasetShell";
import {
  ErrorState,
  SkeletonBlock,
  StatusChip,
  formatDate,
  formatNumber,
  isSessionError,
  toRequestFailure,
  type RequestFailure,
} from "./DatasetStates";

export function ValidationView({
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
  const [validation, setValidation] = useState<DatasetValidationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<RequestFailure | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await getDatasetValidation(accessToken, datasetId);
      setValidation(result);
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

  if (loading) {
    return (
      <div
        aria-busy="true"
        aria-label="Loading validation checks"
        className="flex flex-col gap-5"
      >
        <SkeletonBlock className="h-28" />
        <SkeletonBlock className="h-[520px]" />
      </div>
    );
  }
  if (error) return <ErrorState failure={error} onRetry={() => void load()} />;
  if (!validation) {
    return <ErrorState failure={toRequestFailure(null)} onRetry={() => void load()} />;
  }

  return (
    <ValidationContent
      datasetId={datasetId}
      onRefresh={() => void load()}
      projectId={projectId}
      validation={validation}
    />
  );
}

export function ValidationContent({
  datasetId,
  onRefresh,
  projectId,
  validation,
}: {
  datasetId: string;
  onRefresh: () => void;
  projectId: string;
  validation: DatasetValidationResponse;
}) {
  const failed = validation.checks.filter((check) => check.status === "action_required");
  const ready = validation.status === "ready";
  const columnsHref = datasetViewHref(projectId, datasetId, "columns");
  const cleaningHref = datasetViewHref(projectId, datasetId, "cleaning");
  const versionsHref = datasetViewHref(projectId, datasetId, "versions");

  return (
    <main className="flex flex-col gap-6" aria-label="Dataset validation">
      <section
        className={`flex flex-col gap-4 rounded-xl border px-5 py-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:flex-row sm:items-center sm:justify-between sm:px-8 ${
          ready ? "border-[#d2e8d8] bg-white" : "border-[#fadcd9] bg-white"
        }`}
      >
        <div className="flex items-start gap-4">
          <span
            aria-hidden="true"
            className={`inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full ${
              ready ? "bg-[#d2e8d8] text-[#2f5844]" : "bg-[#ffdad6] text-[#932a22]"
            }`}
          >
            <span className="home-icon text-[24px]">
              {ready ? "verified" : "priority_high"}
            </span>
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display text-[24px] leading-8 text-[#1b1c19]">
                {ready ? "Ready for analysis" : "Almost ready for analysis"}
              </h2>
              <StatusChip tone={ready ? "positive" : "warning"}>
                {ready ? "All checks passed" : `${failed.length} action required`}
              </StatusChip>
            </div>
            <p className="mt-1 max-w-2xl text-[13px] leading-6 text-[#414943]">
              {ready
                ? "Every deterministic check passed for the latest immutable version."
                : `Review the ${failed.length === 1 ? "check" : "checks"} below. Each result comes from the confirmed mapping and the stored artifact; nothing is inferred in the browser.`}
            </p>
          </div>
        </div>
        <button
          className="inline-flex shrink-0 items-center justify-center gap-2 self-start rounded-lg border border-[#c1c8c1] bg-white px-4 py-2 text-[13px] font-semibold text-[#1b1c19] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 sm:self-auto"
          onClick={onRefresh}
          type="button"
        >
          <span aria-hidden="true" className="home-icon text-[17px]">
            refresh
          </span>
          Re-run checks
        </button>
      </section>

      <section className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-[22px] leading-7 text-[#1b1c19]">
              Automated integrity proofs
            </h2>
            <p className="mt-1 text-[12px] leading-5 text-[#717973]">
              Deterministic checks over the confirmed mapping, stored schema, and row
              count.
            </p>
          </div>
          <span className="text-[12px] text-[#717973]">
            Checked {formatDate(validation.checked_at)}
          </span>
        </div>

        <div className="mt-5 flex flex-col gap-3">
          {validation.checks.map((check, index) => (
            <CheckRow
              check={check}
              cleaningHref={cleaningHref}
              columnsHref={columnsHref}
              index={index + 1}
              key={check.key}
              versionsHref={versionsHref}
            />
          ))}
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Fact label="Latest version" value={formatVersion(validation)} />
        <Fact
          label="Rows"
          value={validation.row_count === null ? "—" : formatNumber(validation.row_count)}
        />
        <Fact
          label="Mapping"
          value={validation.mapping_confirmed ? "Confirmed" : "Not confirmed"}
        />
        <Fact
          label="Version kind"
          value={
            validation.version_kind
              ? validation.version_kind.charAt(0).toUpperCase() +
                validation.version_kind.slice(1)
              : "—"
          }
        />
      </section>

      <section className="flex items-start gap-3 rounded-xl bg-[#f5f4ee]/70 px-5 py-4 text-[12px] leading-5 text-[#414943] sm:px-6">
        <span aria-hidden="true" className="home-icon mt-0.5 text-[19px] text-[#2f5844]">
          lock
        </span>
        <p>
          Validation never modifies data. Fixes happen through column mapping or a
          previewed cleaning version; the raw upload remains immutable. Export and PDF
          reporting are not part of this phase.
        </p>
      </section>
    </main>
  );
}

function CheckRow({
  check,
  cleaningHref,
  columnsHref,
  index,
  versionsHref,
}: {
  check: ValidationCheck;
  cleaningHref: string;
  columnsHref: string;
  index: number;
  versionsHref: string;
}) {
  const passed = check.status === "passed";
  const action = actionForCheck(check.key, { cleaningHref, columnsHref, versionsHref });
  return (
    <div
      className={`flex flex-col gap-3 rounded-lg border px-4 py-3.5 sm:flex-row sm:items-start sm:justify-between ${
        passed ? "border-[#e3e3dd] bg-[#f5f4ee]/60" : "border-[#fadcd9] bg-[#fdf0ee]/60"
      }`}
    >
      <div className="flex min-w-0 items-start gap-3">
        <span
          aria-hidden="true"
          className={`mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
            passed ? "bg-[#d2e8d8] text-[#2f5844]" : "bg-[#ffdad6] text-[#932a22]"
          }`}
        >
          <span className="home-icon text-[18px]">
            {passed ? "check" : "priority_high"}
          </span>
        </span>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-[14px] font-semibold text-[#1b1c19]">
              {index}. {check.title}
            </p>
            <StatusChip tone={passed ? "positive" : "warning"}>
              {passed ? "Passed" : "Action required"}
            </StatusChip>
          </div>
          <p className="mt-1 text-[12px] leading-5 text-[#414943]">{check.summary}</p>
          {check.details.length > 0 ? (
            <ul className="mt-1.5 flex flex-col gap-1 text-[12px] leading-5 text-[#717973]">
              {check.details.map((detail) => (
                <li className="flex gap-1.5" key={detail}>
                  <span aria-hidden="true" className="text-[#c1c8c1]">
                    ·
                  </span>
                  {detail}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>
      {action ? (
        <Link
          className="shrink-0 self-start rounded-lg border border-[#c1c8c1] bg-white px-3 py-1.5 text-[12px] font-semibold text-[#1b1c19] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
          href={action.href}
        >
          {action.label}
        </Link>
      ) : null}
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-[#e3e3dd] bg-white px-4 py-3.5">
      <p className="text-[10px] uppercase tracking-[0.08em] text-[#717973]">{label}</p>
      <p className="mt-1 text-[14px] font-semibold text-[#1b1c19]">{value}</p>
    </div>
  );
}

function actionForCheck(
  key: string,
  links: { cleaningHref: string; columnsHref: string; versionsHref: string },
): { href: string; label: string } | null {
  if (key === "required_mapping" || key === "mapped_columns_present") {
    return { href: links.columnsHref, label: "Review mapping" };
  }
  if (key === "column_types") {
    return { href: links.cleaningHref, label: "Preview a type fix" };
  }
  if (key === "row_availability" || key === "version_artifact") {
    return { href: links.versionsHref, label: "Inspect versions" };
  }
  return null;
}

function formatVersion(validation: DatasetValidationResponse): string {
  if (validation.version === null) return "—";
  return `v${validation.version}`;
}
