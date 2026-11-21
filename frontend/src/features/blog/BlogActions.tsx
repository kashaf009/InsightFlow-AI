"use client";

import React, { useState } from "react";

export type BlogActionBusy = "copy" | "pdf" | "revise" | "regenerate" | null;
export type BlogActionErrorKind = Exclude<BlogActionBusy, null>;

export function BlogActions({
  busy,
  canRegenerate,
  canRevise,
  copied,
  disabled = false,
  error = null,
  errorKind = null,
  onCopy,
  onDownloadPdf,
  onRegenerate,
  onRetryError,
  onRevise,
}: {
  busy: BlogActionBusy;
  canRegenerate: boolean;
  canRevise: boolean;
  copied: boolean;
  disabled?: boolean;
  error?: string | null;
  errorKind?: BlogActionErrorKind | null;
  onCopy: () => void;
  onDownloadPdf: () => void;
  onRegenerate: () => void;
  onRetryError?: (() => void) | null;
  onRevise: (instruction: string) => void;
}) {
  const [isRevising, setIsRevising] = useState(false);
  const [instruction, setInstruction] = useState("");

  const locked = disabled || busy !== null;
  const trimmed = instruction.trim();

  return (
    <section aria-label="Article actions" className="ws-blog-actions">
      <div className="ws-blog-actions-row">
        <button
          className="ws-btn3d ws-btn3d--ghost"
          disabled={locked || busy === "copy"}
          onClick={onCopy}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            {copied ? "check" : "content_copy"}
          </span>
          {copied ? "Copied" : "Copy Markdown"}
        </button>

        <button
          className="ws-btn3d ws-btn3d--ghost"
          disabled={locked || busy === "pdf"}
          onClick={onDownloadPdf}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            picture_as_pdf
          </span>
          {busy === "pdf" ? "Preparing PDF…" : "Download PDF"}
        </button>

        <button
          aria-expanded={isRevising}
          className="ws-btn3d ws-btn3d--ghost"
          disabled={locked || !canRevise}
          onClick={() => setIsRevising((open) => !open)}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            edit
          </span>
          Revise
        </button>

        <button
          className="ws-btn3d ws-btn3d--ghost"
          disabled={locked || !canRegenerate}
          onClick={onRegenerate}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            refresh
          </span>
          {busy === "regenerate" ? "Restarting…" : "Regenerate"}
        </button>
      </div>

      <span aria-live="polite" className="ws-blog-copy-status" role="status">
        {copied ? "Markdown copied to clipboard" : ""}
      </span>

      {isRevising ? (
        <form
          className="ws-blog-revise"
          onSubmit={(event) => {
            event.preventDefault();
            if (!trimmed || locked) return;
            onRevise(trimmed);
            setInstruction("");
            setIsRevising(false);
          }}
        >
          <label className="ws-blog-revise-label" htmlFor="blog-revise">
            What should change?
          </label>
          <textarea
            className="ws-blog-field-input ws-blog-revise-input"
            id="blog-revise"
            onChange={(event) => setInstruction(event.target.value)}
            placeholder="e.g. Tighten the introduction and add a concrete example to the second section."
            rows={3}
            value={instruction}
          />
          <div className="ws-blog-revise-actions">
            <button
              className="ws-btn3d ws-btn3d--ghost"
              onClick={() => {
                setIsRevising(false);
                setInstruction("");
              }}
              type="button"
            >
              Cancel
            </button>
            <button className="ws-btn3d" disabled={!trimmed || locked} type="submit">
              {busy === "revise" ? "Revising…" : "Start revision"}
            </button>
          </div>
        </form>
      ) : null}

      {error ? (
        <div className="ws-blog-action-error" role="alert">
          <p>{error}</p>
          {onRetryError && errorKind ? (
            <button
              className="ws-btn3d ws-btn3d--ghost"
              disabled={locked}
              onClick={onRetryError}
              type="button"
            >
              <span aria-hidden="true" className="ws-icon text-[15px]">
                refresh
              </span>
              Try again
            </button>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
