"use client";

import React, { useCallback, useEffect, useState } from "react";

import type { Dataset } from "@/lib/api/datasets";
import {
  CANONICAL_FIELDS,
  emptyMapping,
  getColumnMapping,
  confirmColumnMapping,
  type CanonicalField,
  type ColumnMappingResponse,
  type ConfirmedMapping,
  type MappingSuggestion,
} from "@/lib/api/mapping";

import {
  EmptyState,
  ErrorState,
  SkeletonBlock,
  StatusChip,
  formatDate,
  isSessionError,
  toRequestFailure,
  type RequestFailure,
} from "./DatasetStates";

export function ColumnsView({
  accessToken,
  datasetId,
  onSessionExpired,
}: {
  accessToken: string;
  dataset: Dataset | null;
  datasetId: string;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const [mapping, setMapping] = useState<ColumnMappingResponse | null>(null);
  const [draft, setDraft] = useState<ConfirmedMapping>(emptyMapping);
  const [draftFromSuggestions, setDraftFromSuggestions] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<RequestFailure | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<RequestFailure | null>(null);
  const [savedAt, setSavedAt] = useState<string | null>(null);
  const [justSaved, setJustSaved] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await getColumnMapping(accessToken, datasetId);
      setMapping(result);
      setSavedAt(result.confirmed_at);
      if (result.confirmed_at) {
        setDraft(result.confirmed_mapping);
        setDraftFromSuggestions(false);
      } else {
        setDraft(suggestedMapping(result.suggestions));
        setDraftFromSuggestions(true);
      }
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

  const handleSave = useCallback(async () => {
    setSaving(true);
    setSaveError(null);
    setJustSaved(false);
    try {
      const result = await confirmColumnMapping(accessToken, datasetId, draft);
      setMapping(result);
      setSavedAt(result.confirmed_at);
      setDraft(result.confirmed_mapping);
      setDraftFromSuggestions(false);
      setJustSaved(true);
    } catch (requestError) {
      if (isSessionError(requestError)) {
        onSessionExpired();
        return;
      }
      setSaveError(toRequestFailure(requestError));
    } finally {
      setSaving(false);
    }
  }, [accessToken, datasetId, draft, onSessionExpired]);

  if (loading) {
    return (
      <div
        aria-busy="true"
        aria-label="Loading column mapping"
        className="flex flex-col gap-5"
      >
        <SkeletonBlock className="h-24" />
        <SkeletonBlock className="h-[520px]" />
      </div>
    );
  }
  if (error) return <ErrorState failure={error} onRetry={() => void load()} />;
  if (!mapping || mapping.columns.length === 0) {
    return (
      <EmptyState
        icon="view_column"
        message="The stored schema has no columns to map. Re-upload the source file or check the ingestion result."
        title="No columns available"
      />
    );
  }

  return (
    <ColumnsContent
      draft={draft}
      draftFromSuggestions={draftFromSuggestions}
      justSaved={justSaved}
      mapping={mapping}
      onChange={(field, value) => {
        setDraft((current) => ({ ...current, [field]: value }));
        setJustSaved(false);
      }}
      onSave={() => void handleSave()}
      onUseSuggestions={() => {
        setDraft(suggestedMapping(mapping.suggestions));
        setDraftFromSuggestions(true);
        setJustSaved(false);
      }}
      saveError={saveError}
      savedAt={savedAt}
      saving={saving}
    />
  );
}

export function ColumnsContent({
  draft,
  draftFromSuggestions,
  justSaved,
  mapping,
  onChange,
  onSave,
  onUseSuggestions,
  saveError,
  savedAt,
  saving,
}: {
  draft: ConfirmedMapping;
  draftFromSuggestions: boolean;
  justSaved: boolean;
  mapping: ColumnMappingResponse;
  onChange: (field: CanonicalField, value: string | null) => void;
  onSave: () => void;
  onUseSuggestions: () => void;
  saveError: RequestFailure | null;
  savedAt: string | null;
  saving: boolean;
}) {
  const selected = Object.values(draft).filter((value): value is string =>
    Boolean(value),
  );
  const duplicates = Array.from(
    new Set(selected.filter((value, index) => selected.indexOf(value) !== index)),
  );
  const missingRequired = requiredFieldsMissing(draft);
  const mappedCount = selected.length;
  const draftConfirmed =
    Boolean(savedAt) && mappingsEqual(draft, mapping.confirmed_mapping);
  const suggestionByField = new Map(
    mapping.suggestions.map((suggestion) => [suggestion.field, suggestion]),
  );

  return (
    <main className="flex flex-col gap-6" aria-label="Column mapping">
      <section className="flex flex-col gap-4 rounded-xl border border-[#e3e3dd] bg-white px-5 py-4 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px]">
          <span className="flex items-center gap-2">
            <span aria-hidden="true" className="home-icon text-[18px] text-[#2f5844]">
              check_circle
            </span>
            <strong className="font-semibold text-[#1b1c19]">{mappedCount}</strong>
            <span className="text-[#414943]">
              of {CANONICAL_FIELDS.length} fields mapped
            </span>
          </span>
          <span aria-hidden="true" className="hidden h-3 w-px bg-[#e3e3dd] sm:block" />
          <span
            className={`flex items-center gap-1.5 ${missingRequired.length > 0 ? "text-[#932a22]" : "text-[#2f5844]"}`}
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              {missingRequired.length > 0 ? "error" : "verified"}
            </span>
            {missingRequired.length > 0
              ? `${missingRequired.length} required field${missingRequired.length === 1 ? "" : "s"} missing`
              : "Required fields complete"}
          </span>
          <span className="text-[12px] text-[#717973]">
            {draftFromSuggestions
              ? "Suggestions are prefilled but not saved."
              : "Reviewing the confirmed mapping."}
          </span>
        </div>
        <button
          className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-lg border border-[#c1c8c1] bg-white px-3.5 py-2 text-[13px] font-semibold text-[#1b1c19] transition-colors hover:bg-[#f5f4ee] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 sm:self-auto"
          onClick={onUseSuggestions}
          type="button"
        >
          <span aria-hidden="true" className="home-icon text-[17px]">
            auto_fix_high
          </span>
          Apply suggestions
        </button>
      </section>

      <section className="overflow-hidden rounded-xl border border-[#e3e3dd] bg-white shadow-[0_1px_3px_rgba(20,32,25,0.04)]">
        <div className="hidden border-b border-[#e3e3dd] bg-[#f5f4ee]/70 px-6 py-3 text-[11px] uppercase tracking-[0.08em] text-[#717973] md:grid md:grid-cols-[1.1fr_1fr_auto] md:gap-6">
          <span>Required field & standard type</span>
          <span>Source column in dataset</span>
          <span>Evidence</span>
        </div>
        <div className="divide-y divide-[#e3e3dd]">
          {CANONICAL_FIELDS.map((definition) => {
            const missing = isFieldRequiredMissing(definition, draft);
            const value = draft[definition.field];
            const suggestion = suggestionByField.get(definition.field);
            return (
              <div
                className={`grid gap-4 px-5 py-5 md:grid-cols-[1.1fr_1fr_auto] md:items-start md:gap-6 md:px-6 ${
                  missing ? "bg-[#fdf0ee]/60" : ""
                }`}
                key={definition.field}
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      aria-hidden="true"
                      className={`home-icon text-[19px] ${missing ? "text-[#b44237]" : value ? "text-[#2f5844]" : "text-[#717973]"}`}
                    >
                      {missing
                        ? "error"
                        : value
                          ? "check_circle"
                          : "radio_button_unchecked"}
                    </span>
                    <span className="text-[15px] font-semibold text-[#1b1c19]">
                      {definition.label}
                    </span>
                    <StatusChip
                      tone={definition.requirement === "required" ? "neutral" : "muted"}
                    >
                      {requirementLabel(definition.requirement)}
                    </StatusChip>
                  </div>
                  <p className="mt-1 text-[12px] text-[#717973]">
                    {definition.standardType}
                  </p>
                  <p className="mt-1.5 max-w-md text-[12px] leading-5 text-[#414943]">
                    {definition.help}
                  </p>
                  {missing ? (
                    <p className="mt-2 inline-flex rounded bg-[#ffdad6]/60 px-2 py-1 text-[12px] text-[#932a22]">
                      {definition.requirement === "revenue_alternative"
                        ? "Map revenue, or map both quantity and unit price."
                        : "Required field has no source column."}
                    </p>
                  ) : null}
                </div>

                <div className="min-w-0">
                  <label className="sr-only" htmlFor={`mapping-${definition.field}`}>
                    {definition.label} source column
                  </label>
                  <select
                    className="w-full rounded-lg border border-[#c1c8c1] bg-white px-3 py-2.5 text-[13px] text-[#1b1c19] outline-none transition-colors focus:border-[#2f5844] focus:ring-2 focus:ring-[#47715b]/20"
                    id={`mapping-${definition.field}`}
                    onChange={(event) =>
                      onChange(definition.field, event.target.value || null)
                    }
                    value={value ?? ""}
                  >
                    <option value="">Unassigned — select a column</option>
                    {mapping.columns.map((column) => (
                      <option key={column.name} value={column.name}>
                        {column.name}
                        {column.inferred_type ? ` (${column.inferred_type})` : ""}
                      </option>
                    ))}
                  </select>
                  {duplicates.includes(value ?? "") ? (
                    <p className="mt-2 text-[12px] text-[#932a22]" role="alert">
                      This column is already assigned to another field.
                    </p>
                  ) : null}
                  {!savedAt && suggestion ? (
                    <p className="mt-2 text-[12px] leading-5 text-[#717973]">
                      {suggestion.reason}
                    </p>
                  ) : null}
                </div>

                <div className="flex flex-wrap items-center gap-2 md:flex-col md:items-end">
                  <SuggestionBadge suggestion={suggestion} confirmed={draftConfirmed} />
                  {value === suggestion?.suggested_column && suggestion ? (
                    <span className="text-[11px] text-[#717973]">Matches suggestion</span>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>

        <div className="flex flex-col gap-3 border-t border-[#e3e3dd] bg-[#f5f4ee]/40 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="text-[12px] leading-5 text-[#414943]">
            {justSaved ? (
              <span className="inline-flex items-center gap-1.5 font-medium text-[#2f5844]">
                <span aria-hidden="true" className="home-icon text-[17px]">
                  check_circle
                </span>
                Mapping confirmed and saved.
              </span>
            ) : savedAt ? (
              <span>Last confirmed {formatDate(savedAt)}.</span>
            ) : (
              <span>
                Confirming the mapping saves it to this dataset. Source values stay
                unchanged.
              </span>
            )}
            {saveError ? (
              <p className="mt-2 text-[#932a22]" role="alert">
                {saveError.message} {saveError.nextStep}
                {saveError.requestId ? (
                  <span className="block font-mono text-[11px] text-[#717973]">
                    Request ID: {saveError.requestId}
                  </span>
                ) : null}
              </p>
            ) : null}
          </div>
          <button
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={saving || duplicates.length > 0 || missingRequired.length > 0}
            onClick={onSave}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              {saving ? "progress_activity" : "done_all"}
            </span>
            {saving
              ? "Confirming…"
              : savedAt
                ? "Update confirmed mapping"
                : "Confirm mapping"}
          </button>
        </div>
      </section>

      <section className="flex items-start gap-3 rounded-xl bg-[#f5f4ee]/70 px-5 py-4 text-[13px] leading-5 text-[#414943] sm:px-6">
        <span aria-hidden="true" className="home-icon mt-0.5 text-[20px] text-[#2f5844]">
          lightbulb
        </span>
        <div>
          <p className="font-semibold text-[#1b1c19]">Why mapping matters</p>
          <p className="mt-1 max-w-3xl">
            Mapping links your source headers to the fields used by deterministic metrics
            and validation. Suggestions are read-only evidence; nothing is saved until you
            confirm. Raw upload values are never modified by mapping.
          </p>
        </div>
      </section>
    </main>
  );
}

function SuggestionBadge({
  confirmed,
  suggestion,
}: {
  confirmed: boolean;
  suggestion: MappingSuggestion | undefined;
}) {
  if (confirmed) return <StatusChip tone="positive">Confirmed</StatusChip>;
  if (!suggestion || suggestion.confidence === "none") {
    return <StatusChip tone="warning">No match</StatusChip>;
  }
  const label =
    suggestion.confidence === "high"
      ? "Suggested"
      : `Suggested · ${suggestion.confidence}`;
  return <StatusChip tone="positive">{label}</StatusChip>;
}

function mappingsEqual(left: ConfirmedMapping, right: ConfirmedMapping): boolean {
  return CANONICAL_FIELDS.every(
    (definition) => left[definition.field] === right[definition.field],
  );
}

function suggestedMapping(suggestions: MappingSuggestion[]): ConfirmedMapping {
  const mapping = emptyMapping();
  for (const suggestion of suggestions) {
    if (suggestion.suggested_column) {
      mapping[suggestion.field] = suggestion.suggested_column;
    }
  }
  return mapping;
}

function requiredFieldsMissing(mapping: ConfirmedMapping): CanonicalField[] {
  return CANONICAL_FIELDS.filter((definition) =>
    isFieldRequiredMissing(definition, mapping),
  ).map((definition) => definition.field);
}

function isFieldRequiredMissing(
  definition: (typeof CANONICAL_FIELDS)[number],
  mapping: ConfirmedMapping,
): boolean {
  if (definition.requirement === "required") return mapping[definition.field] === null;
  if (definition.requirement === "revenue_alternative") {
    const revenueCovered =
      mapping.revenue !== null ||
      (mapping.quantity !== null && mapping.unit_price !== null);
    return !revenueCovered;
  }
  return false;
}

function requirementLabel(requirement: string): string {
  if (requirement === "required") return "Required";
  if (requirement === "revenue_alternative") return "Revenue fallback";
  return "Optional";
}
