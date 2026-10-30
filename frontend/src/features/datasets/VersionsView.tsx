"use client";

import React, { useCallback, useEffect, useState } from "react";

import {
  getVersionAudit,
  listDatasetVersions,
  type DatasetVersionAuditResponse,
  type DatasetVersionItem,
  type DatasetVersionListResponse,
} from "@/lib/api/versions";

import {
  EmptyState,
  ErrorState,
  SkeletonBlock,
  StatusChip,
  formatDate,
  formatNumber,
  formatPreviewValue,
  isSessionError,
  toRequestFailure,
  type RequestFailure,
} from "./DatasetStates";

export function VersionsView({
  accessToken,
  datasetId,
  onSessionExpired,
}: {
  accessToken: string;
  datasetId: string;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const [versions, setVersions] = useState<DatasetVersionListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<RequestFailure | null>(null);
  const [audits, setAudits] = useState<Record<string, DatasetVersionAuditResponse>>({});
  const [auditError, setAuditError] = useState<Record<string, RequestFailure>>({});
  const [auditLoading, setAuditLoading] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await listDatasetVersions(accessToken, datasetId);
      setVersions(result);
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

  const toggleAudit = useCallback(
    async (versionId: string) => {
      if (expanded === versionId) {
        setExpanded(null);
        return;
      }
      setExpanded(versionId);
      if (audits[versionId]) return;
      setAuditLoading(versionId);
      setAuditError((current) => {
        const next = { ...current };
        delete next[versionId];
        return next;
      });
      try {
        const result = await getVersionAudit(accessToken, datasetId, versionId);
        setAudits((current) => ({ ...current, [versionId]: result }));
      } catch (requestError) {
        if (isSessionError(requestError)) {
          onSessionExpired();
          return;
        }
        setAuditError((current) => ({
          ...current,
          [versionId]: toRequestFailure(requestError),
        }));
      } finally {
        setAuditLoading(null);
      }
    },
    [accessToken, audits, datasetId, expanded, onSessionExpired],
  );

  if (loading) {
    return (
      <div
        aria-busy="true"
        aria-label="Loading versions"
        className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]"
      >
        <SkeletonBlock className="h-[560px]" />
        <SkeletonBlock className="h-72" />
      </div>
    );
  }
  if (error) return <ErrorState failure={error} onRetry={() => void load()} />;
  if (!versions || versions.versions.length === 0) {
    return (
      <EmptyState
        icon="history"
        message="No stored versions were returned for this dataset."
        title="No versions yet"
      />
    );
  }

  return (
    <VersionsContent
      auditError={auditError}
      auditLoading={auditLoading}
      audits={audits}
      expanded={expanded}
      onToggleAudit={(versionId) => void toggleAudit(versionId)}
      versions={versions.versions}
    />
  );
}

export function VersionsContent({
  auditError,
  auditLoading,
  audits,
  expanded,
  onToggleAudit,
  versions,
}: {
  auditError: Record<string, RequestFailure>;
  auditLoading: string | null;
  audits: Record<string, DatasetVersionAuditResponse>;
  expanded: string | null;
  onToggleAudit: (versionId: string) => void;
  versions: DatasetVersionItem[];
}) {
  const ordered = [...versions].sort((left, right) => right.version - left.version);
  const raw = versions.find((version) => version.kind === "raw");
  const latest = versions.find((version) => version.is_latest) ?? ordered[0];

  return (
    <main className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      <div className="min-w-0">
        <div className="mb-5">
          <p className="text-[10px] uppercase tracking-[0.1em] text-[#717973]">
            Deterministic provenance
          </p>
          <h2 className="mt-1 font-display text-[26px] leading-8 text-[#1b1c19]">
            Dataset lineage & versions
          </h2>
          <p className="mt-2 max-w-2xl text-[13px] leading-6 text-[#414943]">
            Every applied cleaning creates a new immutable snapshot with a parent link.
            The raw upload is never modified or deleted.
          </p>
        </div>

        <ol className="relative flex flex-col gap-4 border-l border-[#e3e3dd] pl-6">
          {ordered.map((version) => (
            <VersionCard
              audit={audits[version.id]}
              auditError={auditError[version.id]}
              auditLoading={auditLoading === version.id}
              expanded={expanded === version.id}
              key={version.id}
              onToggleAudit={() => onToggleAudit(version.id)}
              parent={versions.find((item) => item.id === version.parent_version_id)}
              version={version}
            />
          ))}
        </ol>
      </div>

      <aside className="flex flex-col gap-4 lg:sticky lg:top-24">
        <section className="rounded-xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
          <h2 className="font-display text-[19px] leading-7 text-[#1b1c19]">
            Lineage facts
          </h2>
          <dl className="mt-4 flex flex-col gap-3 text-[12px]">
            <FactRow label="Stored versions" value={formatNumber(versions.length)} />
            <FactRow
              label="Latest version"
              value={latest ? `v${latest.version} · ${kindLabel(latest.kind)}` : "—"}
            />
            <FactRow
              label="Raw source"
              value={raw ? `v${raw.version} · locked` : "Not returned"}
            />
            <FactRow
              label="Cleaned snapshots"
              value={formatNumber(
                versions.filter((version) => version.kind === "cleaned").length,
              )}
            />
          </dl>
        </section>

        <section className="rounded-xl bg-[#f5f4ee]/70 p-4 text-[12px] leading-5 text-[#414943]">
          <p className="flex items-center gap-2 font-semibold text-[#1b1c19]">
            <span aria-hidden="true" className="home-icon text-[18px] text-[#2f5844]">
              verified_user
            </span>
            Immutable source policy
          </p>
          <p className="mt-2">
            Raw version 1 is read-only. Cleaning never overwrites it; applying a preview
            writes a child version and an audit record that points to the exact source
            version and approval.
          </p>
        </section>

        <section className="rounded-xl border border-[#e3e3dd] bg-white p-4 text-[12px] leading-5 text-[#414943]">
          <p className="flex items-center gap-2 font-semibold text-[#1b1c19]">
            <span aria-hidden="true" className="home-icon text-[18px] text-[#4f6356]">
              account_tree
            </span>
            Branching
          </p>
          <p className="mt-2">
            A preview can target any owned version, so you can branch from an earlier
            snapshot without altering existing history. Rollback is a
            restore-as-new-version, not a rewrite.
          </p>
        </section>
      </aside>
    </main>
  );
}

function VersionCard({
  audit,
  auditError,
  auditLoading,
  expanded,
  onToggleAudit,
  parent,
  version,
}: {
  audit: DatasetVersionAuditResponse | undefined;
  auditError: RequestFailure | undefined;
  auditLoading: boolean;
  expanded: boolean;
  onToggleAudit: () => void;
  parent: DatasetVersionItem | undefined;
  version: DatasetVersionItem;
}) {
  const isRaw = version.kind === "raw";
  return (
    <li className="relative">
      <span
        aria-hidden="true"
        className={`absolute -left-[31px] top-5 flex h-4 w-4 items-center justify-center rounded-full border-2 border-[#faf9f3] ${
          version.is_latest ? "bg-[#2f5844]" : isRaw ? "bg-[#c1c8c1]" : "bg-[#4f6356]"
        }`}
      />
      <section
        className={`rounded-xl border p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] ${
          isRaw ? "border-[#e3e3dd] bg-[#f5f4ee]/60" : "border-[#e3e3dd] bg-white"
        }`}
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[12px] font-semibold text-[#2f5844]">
                v{version.version}
              </span>
              {version.is_latest ? <StatusChip tone="positive">Latest</StatusChip> : null}
              <StatusChip tone={isRaw ? "muted" : "neutral"}>
                {isRaw ? "Raw · locked" : "Cleaned"}
              </StatusChip>
              {!version.parquet_ready ? (
                <StatusChip tone="warning">Artifact unavailable</StatusChip>
              ) : null}
            </div>
            <h3 className="mt-2 font-display text-[20px] leading-7 text-[#1b1c19]">
              {isRaw
                ? "Raw file ingestion"
                : `Cleaned version ${version.version}${parent ? ` · from v${parent.version}` : ""}`}
            </h3>
          </div>
          <span className="text-[12px] text-[#717973]">
            {formatDate(version.created_at)}
          </span>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[12px] text-[#414943]">
          <span className="flex items-center gap-1.5">
            <span aria-hidden="true" className="home-icon text-[16px] text-[#717973]">
              table_rows
            </span>
            {version.row_count === null
              ? "row count unavailable"
              : `${formatNumber(version.row_count)} rows`}
          </span>
          {parent ? (
            <span className="text-[#717973]">Parent v{parent.version}</span>
          ) : (
            <span className="text-[#717973]">Root snapshot</span>
          )}
          {version.cleaning_run_id ? (
            <span className="font-mono text-[11px] text-[#717973]">
              run {shortId(version.cleaning_run_id)}
            </span>
          ) : null}
        </div>

        {isRaw ? (
          <p className="mt-3 flex items-start gap-2 rounded-lg border border-[#e3e3dd] bg-white/70 p-3 text-[12px] leading-5 text-[#414943]">
            <span
              aria-hidden="true"
              className="home-icon mt-0.5 text-[16px] text-[#2f5844]"
            >
              lock
            </span>
            Read-only source snapshot. Cleaning writes child versions and never edits this
            artifact.
          </p>
        ) : null}

        <div className="mt-4 border-t border-[#e3e3dd] pt-3">
          <button
            aria-expanded={expanded}
            className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[#2f5844] transition-colors hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            onClick={onToggleAudit}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[17px]">
              {expanded ? "expand_less" : "receipt_long"}
            </span>
            {expanded ? "Hide audit trail" : "Inspect audit trail"}
          </button>
          {expanded ? (
            <AuditPanel audit={audit} error={auditError} loading={auditLoading} />
          ) : null}
        </div>
      </section>
    </li>
  );
}

function AuditPanel({
  audit,
  error,
  loading,
}: {
  audit: DatasetVersionAuditResponse | undefined;
  error: RequestFailure | undefined;
  loading: boolean;
}) {
  if (loading) {
    return <SkeletonBlock className="mt-3 h-28" />;
  }
  if (error) {
    return (
      <p
        className="mt-3 rounded-lg bg-[#fdf0ee] p-3 text-[12px] text-[#932a22]"
        role="alert"
      >
        {error.message} {error.nextStep}
      </p>
    );
  }
  if (!audit) return null;

  return (
    <div className="mt-3 rounded-lg bg-[#f5f4ee]/70 p-3.5">
      {!audit.applied ? (
        <p className="text-[12px] leading-5 text-[#414943]">
          This is the raw source version. No cleaning operation has been applied to it.
        </p>
      ) : (
        <>
          <dl className="grid gap-2 text-[12px] sm:grid-cols-2">
            <FactRow
              label="Source version"
              value={audit.source_version_id ? shortId(audit.source_version_id) : "—"}
            />
            <FactRow
              label="Approved"
              value={
                audit.approved
                  ? audit.approved_by
                    ? `Yes · ${shortId(audit.approved_by)}`
                    : "Yes"
                  : "No high-impact approval"
              }
            />
            <FactRow
              label="Preview"
              value={audit.preview_id ? shortId(audit.preview_id) : "—"}
            />
            <FactRow label="Run status" value={audit.run_status ?? "—"} />
            <FactRow label="Run ID" value={audit.run_id ? shortId(audit.run_id) : "—"} />
            <FactRow
              label="Finished"
              value={formatDate(audit.finished_at ?? undefined)}
            />
          </dl>

          <div className="mt-3 overflow-x-auto rounded-lg border border-[#e3e3dd] bg-white">
            <table className="w-full min-w-[480px] text-left text-[12px]">
              <thead className="border-b border-[#e3e3dd] bg-[#f5f4ee] text-[10px] uppercase tracking-[0.08em] text-[#717973]">
                <tr>
                  <th className="px-3 py-2 font-medium" scope="col">
                    Operation
                  </th>
                  <th className="px-3 py-2 font-medium" scope="col">
                    Parameters
                  </th>
                  <th className="px-3 py-2 text-right font-medium" scope="col">
                    Rows
                  </th>
                  <th className="px-3 py-2 text-right font-medium" scope="col">
                    Cells
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#e3e3dd]/70">
                {audit.operations.length === 0 ? (
                  <tr>
                    <td className="px-3 py-3 text-[#717973]" colSpan={4}>
                      No operation rows were recorded for this version.
                    </td>
                  </tr>
                ) : (
                  audit.operations.map((operation) => (
                    <tr key={operation.id}>
                      <td className="px-3 py-2 font-mono text-[#1b1c19]">
                        {operation.operation_type}
                      </td>
                      <td className="max-w-[240px] truncate px-3 py-2 font-mono text-[11px] text-[#717973]">
                        {formatPreviewValue(operation.parameters)}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums text-[#414943]">
                        {formatNumber(operation.affected_rows)}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums text-[#414943]">
                        {formatNumber(operation.affected_cells)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

function FactRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-[#717973]">{label}</dt>
      <dd className="truncate font-medium text-[#1b1c19]">{value}</dd>
    </div>
  );
}

function kindLabel(kind: string): string {
  return kind.charAt(0).toUpperCase() + kind.slice(1);
}

function shortId(value: string): string {
  return value.length > 8 ? value.slice(0, 8) : value;
}
