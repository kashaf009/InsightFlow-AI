"use client";

import React, { useState } from "react";

import type { BlogBriefInput, BlogResearchMode, BlogTone } from "@/lib/api/blog";

import {
  BLOG_IMAGE_OPTIONS,
  BLOG_LENGTH_OPTIONS,
  BLOG_RESEARCH_OPTIONS,
  BLOG_TONE_OPTIONS,
  buildBlogBriefInput,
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
  disabled = false,
  busy = false,
}: {
  value: string;
  onValueChange: (value: string) => void;
  onSubmit: (message: string, brief: BlogBriefInput) => void;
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
      className="ws-card rounded-2xl p-4"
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
        className="ws-blog-composer-input"
        disabled={locked}
        id="blog-brief"
        onChange={(event) => {
          onValueChange(event.target.value);
          if (validationError) setValidationError(null);
        }}
        onKeyDown={(event) => {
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
        <p className="mt-2 text-[13px] text-[#fca5a5]" id="blog-brief-error" role="alert">
          {validationError}
        </p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <button
          aria-expanded={showOptions}
          className="ws-btn3d ws-btn3d--ghost"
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
          <span className="hidden text-[12px] text-[#7f9ab9] sm:inline">
            ⌘ / Ctrl + Enter
          </span>
          <button
            className="ws-btn3d ws-btn3d--primary"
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
          <label className="ws-blog-field">
            <span>Audience</span>
            <input
              className="ws-blog-field-input"
              disabled={locked}
              onChange={(event) => setAudience(event.target.value)}
              placeholder="e.g. small business owners"
              value={audience}
            />
          </label>
          <label className="ws-blog-field">
            <span>Tone</span>
            <select
              className="ws-blog-field-input"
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
          <label className="ws-blog-field">
            <span>Length</span>
            <select
              className="ws-blog-field-input"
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
            <label className="ws-blog-field">
              <span>Custom words (300–8000)</span>
              <input
                className="ws-blog-field-input"
                disabled={locked}
                inputMode="numeric"
                onChange={(event) => setCustomLength(event.target.value)}
                type="number"
                value={customLength}
              />
            </label>
          ) : null}
          <label className="ws-blog-field">
            <span>Research</span>
            <select
              className="ws-blog-field-input"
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
          <label className="ws-blog-field">
            <span>Images</span>
            <select
              className="ws-blog-field-input"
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
              className="ws-blog-field-input"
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
