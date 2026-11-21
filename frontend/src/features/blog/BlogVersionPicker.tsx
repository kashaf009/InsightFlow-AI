"use client";

import React from "react";

import type { BlogVersionOption } from "./blog-version-model";

export function BlogVersionPicker({
  isViewingOlder,
  onBackToLatest,
  onSelect,
  options,
  selectedId,
  summary,
}: {
  isViewingOlder: boolean;
  onBackToLatest: () => void;
  onSelect: (documentId: string) => void;
  options: BlogVersionOption[];
  selectedId: string | null;
  summary: string;
}) {
  if (options.length === 0) return null;

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="text-[11px] tabular-nums text-[#93aac8]">{summary}</span>

      {options.length > 1 ? (
        <label className="inline-flex items-center">
          <span className="sr-only">Select article version</span>
          <select
            className="ws-blog-field-input !w-auto !max-w-40 !rounded-md !px-2 !py-1 !text-[11px] !normal-case !tracking-normal focus:!border-blog-aqua/75"
            onChange={(event) => onSelect(event.target.value)}
            value={selectedId ?? ""}
          >
            {options.map((option) => (
              <option key={option.id} value={option.id}>
                {option.label}
                {option.isLatest ? " (latest)" : ""}
              </option>
            ))}
          </select>
        </label>
      ) : null}

      {isViewingOlder ? (
        <button
          className="ws-btn3d ws-btn3d--ghost !gap-1 !rounded-md !px-2 !py-1 text-[11px]"
          onClick={onBackToLatest}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[14px]">
            rollback
          </span>
          Back to latest
        </button>
      ) : null}
    </div>
  );
}
