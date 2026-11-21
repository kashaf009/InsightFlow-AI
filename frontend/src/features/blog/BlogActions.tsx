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
    <section
      aria-label="Article actions"
      className="ws-blog-actions !border-blog-glow/15 !bg-blog-abyss/40 !px-4 !pb-5 !pt-4 backdrop-blur"
      data-blog-reveal
    >
      <div className="ws-blog-actions-row">
        <button
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3 !py-2 text-[11.5px] font-semibold"
          data-blog-magnetic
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
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3 !py-2 text-[11.5px] font-semibold"
          data-blog-magnetic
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
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3 !py-2 text-[11.5px] font-semibold"
          data-blog-magnetic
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
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3 !py-2 text-[11.5px] font-semibold"
          data-blog-magnetic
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

      <span
        aria-live="polite"
        className="ws-blog-copy-status min-h-0 text-[11.5px] text-emerald-300"
        role="status"
      >
        {copied ? "Markdown copied to clipboard" : ""}
      </span>

      {isRevising ? (
        <form
          className="ws-blog-revise !rounded-xl !border !border-blog-glow/20 !bg-blog-deep/75 !p-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (!trimmed || locked) return;
            onRevise(trimmed);
            setInstruction("");
            setIsRevising(false);
          }}
        >
          <label
            className="ws-blog-revise-label text-[11px] font-semibold uppercase tracking-[0.06em] text-blog-mist"
            htmlFor="blog-revise"
          >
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
              className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3 !py-2 text-[11.5px] font-semibold"
              data-blog-magnetic
              onClick={() => {
                setIsRevising(false);
                setInstruction("");
              }}
              type="button"
            >
              Cancel
            </button>
            <button
              className="ws-btn3d ws-btn3d--primary !gap-2 !rounded-xl !px-3.5 !py-2 text-[11.5px] font-semibold"
              data-blog-magnetic
              disabled={!trimmed || locked}
              type="submit"
            >
              {busy === "revise" ? "Revising…" : "Start revision"}
            </button>
          </div>
        </form>
      ) : null}

      {error ? (
        <div
          className="ws-blog-action-error !rounded-xl !bg-red-400/10 !px-3 !py-2 text-[11.5px] !text-red-200"
          role="alert"
        >
          <p>{error}</p>
          {onRetryError && errorKind ? (
            <button
              className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3 !py-2 text-[11.5px] font-semibold"
              data-blog-magnetic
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
