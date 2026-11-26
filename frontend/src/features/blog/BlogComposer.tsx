"use client";

import React, { useState } from "react";

import type { BlogBriefInput, BlogResearchMode, BlogTone } from "@/lib/api/blog";

import {
  BLOG_IMAGE_OPTIONS,
  BLOG_LENGTH_OPTIONS,
  BLOG_RESEARCH_OPTIONS,
  BLOG_TONE_OPTIONS,
  buildBlogBriefInput,
  isBlogStopCommand,
  isSubmitShortcut,
  normalizeKeywords,
  resolveTargetWordCount,
  validateBlogBrief,
  type BlogLengthSelection,
} from "./blog-workspace-model";

export function BlogComposer({
  value,
  onValueChange,
  onSubmit,
  onStop,
  disabled = false,
  busy = false,
}: {
  value: string;
  onValueChange: (value: string) => void;
  onSubmit: (message: string, brief: BlogBriefInput) => void;
  onStop?: () => void;
  disabled?: boolean;
  busy?: boolean;
}) {
  const [showOptions, setShowOptions] = useState(false);
  const [audience, setAudience] = useState("");
  const [tone, setTone] = useState<BlogTone | "">("");
  const [length, setLength] = useState<BlogLengthSelection>("1200");
  const [customLength, setCustomLength] = useState("1200");
  const [researchMode, setResearchMode] = useState<BlogResearchMode>("auto");
  const [imageMode, setImageMode] = useState<"auto" | "always" | "never">("auto");
  const [keywords, setKeywords] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  const locked = disabled || busy;

  function handleSubmit() {
    if (locked) return;
    if (onStop && isBlogStopCommand(value)) {
      setValidationError(null);
      onValueChange("");
      onStop();
      return;
    }
    const error = validateBlogBrief(value);
    if (error) {
      setValidationError(error);
      return;
    }
    const brief = buildBlogBriefInput({
      audience,
      tone,
      researchMode,
      imageMode,
      targetWordCount: resolveTargetWordCount(length, customLength),
      keywords: normalizeKeywords(keywords),
    });
    setValidationError(null);
    onSubmit(value.trim(), brief);
    onValueChange("");
  }

  return (
    <form
      className="ws-card rounded-2xl border border-blog-glow/20 bg-gradient-to-b from-blog-ocean/90 to-blog-deep/95 p-4 shadow-[inset_0_1px_0_rgba(186,230,253,0.1),0_18px_46px_rgba(2,10,26,0.46)] transition-all duration-200 focus-within:-translate-y-0.5 focus-within:border-blog-aqua/50 focus-within:shadow-[inset_0_1px_0_rgba(186,230,253,0.16),0_22px_54px_rgba(2,10,26,0.5),0_0_0_1px_rgba(56,189,248,0.16)]"
      data-blog-reveal
      onSubmit={(event) => {
        event.preventDefault();
        handleSubmit();
      }}
    >
      <label className="sr-only" htmlFor="blog-brief">
        Article brief
      </label>
      <textarea
        aria-describedby={validationError ? "blog-brief-error" : undefined}
        aria-invalid={validationError ? true : undefined}
        className="ws-blog-composer-input !rounded-2xl !border-blog-glow/20 !bg-[#030f24]/70 !p-4 !text-[15px] !leading-relaxed !shadow-[inset_0_1px_3px_rgba(2,10,26,0.5)] focus:!border-blog-aqua/80 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.16),0_0_30px_rgba(56,189,248,0.12)]"
        disabled={locked}
        id="blog-brief"
        onChange={(event) => {
          onValueChange(event.target.value);
          if (validationError) setValidationError(null);
        }}
        onKeyDown={(event) => {
          if (
            onStop &&
            event.key === "Enter" &&
            !event.shiftKey &&
            isBlogStopCommand(value)
          ) {
            event.preventDefault();
            handleSubmit();
            return;
          }
          if (isSubmitShortcut(event.key, event.metaKey, event.ctrlKey)) {
            event.preventDefault();
            handleSubmit();
          }
        }}
        placeholder="Describe the article you want, who it is for, and any key points to include…"
        rows={4}
        value={value}
      />

      {validationError ? (
        <p className="mt-2 text-[13px] text-red-300" id="blog-brief-error" role="alert">
          {validationError}
        </p>
      ) : null}

      {onStop ? (
        <p className="mt-2 text-[11px] text-blog-mist/80">
          Type <span className="font-mono text-blog-glow">stop</span> + Enter to pause
          this article.
        </p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <button
          aria-expanded={showOptions}
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3.5 !py-2 text-[12.5px] font-semibold"
          data-blog-magnetic
          disabled={locked}
          onClick={() => setShowOptions((current) => !current)}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[16px]">
            {showOptions ? "expand_less" : "tune"}
          </span>
          {showOptions ? "Hide options" : "Brief options"}
        </button>
        <div className="flex items-center gap-3">
          <span className="hidden rounded-md border border-blog-glow/15 bg-blog-deep/60 px-2 py-1 font-mono text-[11px] text-blog-mist/80 sm:inline">
            ⌘ / Ctrl + Enter
          </span>
          <button
            className="ws-btn3d ws-btn3d--primary !gap-2 !rounded-xl !px-4 !py-2 text-[12.5px] font-semibold"
            data-blog-magnetic
            disabled={locked || !value.trim()}
            type="submit"
          >
            <span aria-hidden="true" className="ws-icon text-[16px]">
              {busy ? "progress_activity" : "auto_awesome"}
            </span>
            {busy ? "Starting…" : "Write article"}
          </button>
        </div>
      </div>

      {showOptions ? (
        <div className="ws-blog-options mt-4 grid gap-3 sm:grid-cols-2" data-ws-reveal>
          <label className="ws-blog-field text-[11px] font-semibold uppercase tracking-[0.08em] text-blog-mist/80">
            <span>Audience</span>
            <input
              className="ws-blog-field-input !rounded-lg !border-blog-glow/20 !bg-[#04122b]/80 !text-[13px] !normal-case !tracking-normal focus:!border-blog-aqua/75 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.12)]"
              disabled={locked}
              onChange={(event) => setAudience(event.target.value)}
              placeholder="e.g. small business owners"
              value={audience}
            />
          </label>
          <label className="ws-blog-field text-[11px] font-semibold uppercase tracking-[0.08em] text-blog-mist/80">
            <span>Tone</span>
            <select
              className="ws-blog-field-input !rounded-lg !border-blog-glow/20 !bg-[#04122b]/80 !text-[13px] !normal-case !tracking-normal focus:!border-blog-aqua/75 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.12)]"
              disabled={locked}
              onChange={(event) => setTone(event.target.value as BlogTone | "")}
              value={tone}
            >
              <option value="">Default</option>
              {BLOG_TONE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="ws-blog-field text-[11px] font-semibold uppercase tracking-[0.08em] text-blog-mist/80">
            <span>Length</span>
            <select
              className="ws-blog-field-input !rounded-lg !border-blog-glow/20 !bg-[#04122b]/80 !text-[13px] !normal-case !tracking-normal focus:!border-blog-aqua/75 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.12)]"
              disabled={locked}
              onChange={(event) => setLength(event.target.value as BlogLengthSelection)}
              value={length}
            >
              {BLOG_LENGTH_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          {length === "custom" ? (
            <label className="ws-blog-field text-[11px] font-semibold uppercase tracking-[0.08em] text-blog-mist/80">
              <span>Custom words (300–5000)</span>
              <input
                className="ws-blog-field-input !rounded-lg !border-blog-glow/20 !bg-[#04122b]/80 !text-[13px] !normal-case !tracking-normal focus:!border-blog-aqua/75 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.12)]"
                disabled={locked}
                inputMode="numeric"
                onChange={(event) => setCustomLength(event.target.value)}
                type="number"
                value={customLength}
              />
            </label>
          ) : null}
          <label className="ws-blog-field text-[11px] font-semibold uppercase tracking-[0.08em] text-blog-mist/80">
            <span>Research</span>
            <select
              className="ws-blog-field-input !rounded-lg !border-blog-glow/20 !bg-[#04122b]/80 !text-[13px] !normal-case !tracking-normal focus:!border-blog-aqua/75 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.12)]"
              disabled={locked}
              onChange={(event) =>
                setResearchMode(event.target.value as BlogResearchMode)
              }
              value={researchMode}
            >
              {BLOG_RESEARCH_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="ws-blog-field text-[11px] font-semibold uppercase tracking-[0.08em] text-blog-mist/80">
            <span>Images</span>
            <select
              className="ws-blog-field-input !rounded-lg !border-blog-glow/20 !bg-[#04122b]/80 !text-[13px] !normal-case !tracking-normal focus:!border-blog-aqua/75 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.12)]"
              disabled={locked}
              onChange={(event) =>
                setImageMode(event.target.value as "auto" | "always" | "never")
              }
              value={imageMode}
            >
              {BLOG_IMAGE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="ws-blog-field sm:col-span-2">
            <span>Keywords (comma separated)</span>
            <input
              className="ws-blog-field-input !rounded-lg !border-blog-glow/20 !bg-[#04122b]/80 !text-[13px] !normal-case !tracking-normal focus:!border-blog-aqua/75 focus:!shadow-[0_0_0_2px_rgba(56,189,248,0.12)]"
              disabled={locked}
              onChange={(event) => setKeywords(event.target.value)}
              placeholder="data quality, cohort analysis"
              value={keywords}
            />
          </label>
        </div>
      ) : null}
    </form>
  );
}
