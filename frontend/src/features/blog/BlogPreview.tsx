"use client";

import React, { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

import type { BlogPreview } from "@/lib/api/blog";

import {
  extractMarkdownToc,
  rehypeHeadingIds,
  resolvePreviewMarkdown,
} from "./blog-preview-model";
import { SourceStrip } from "./SourceStrip";

type PreviewTab = "preview" | "sources";

export function BlogPreview({
  preview,
  isLoading,
  error,
  onRetry,
}: {
  preview: BlogPreview | null;
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  const [tab, setTab] = useState<PreviewTab>("preview");

  const markdown = useMemo(
    () => (preview ? resolvePreviewMarkdown(preview.markdown, preview.images) : ""),
    [preview],
  );
  const toc = useMemo(() => extractMarkdownToc(markdown), [markdown]);

  if (error) {
    return (
      <div className="ws-blog-preview-state" role="alert">
        <span aria-hidden="true" className="ws-icon text-[22px] text-[#fca5a5]">
          error
        </span>
        <p className="ws-blog-preview-message">{error}</p>
        <button className="ws-btn3d ws-btn3d--ghost" onClick={onRetry} type="button">
          <span aria-hidden="true" className="ws-icon text-[16px]">
            refresh
          </span>
          Try again
        </button>
      </div>
    );
  }

  if (!preview) {
    return (
      <div className="ws-blog-preview-state">
        {isLoading ? (
          <>
            <span aria-hidden="true" className="ws-blog-spinner" />
            <p className="ws-blog-preview-message">Loading the article…</p>
          </>
        ) : (
          <>
            <span aria-hidden="true" className="ws-icon text-[28px] text-[#7dd3fc]">
              article
            </span>
            <p className="ws-blog-preview-message">
              Your finished article will appear here.
            </p>
          </>
        )}
      </div>
    );
  }

  return (
    <div className="ws-blog-preview-body">
      <div className="ws-blog-preview-meta">
        <span className="ws-blog-preview-version">Version {preview.version}</span>
        <h3 className="ws-blog-preview-title">{preview.title}</h3>
        <p className="ws-blog-preview-stats">
          {preview.word_count.toLocaleString()} words · {preview.reading_time_minutes} min
          read · {preview.sources.length} source
          {preview.sources.length === 1 ? "" : "s"}
        </p>
      </div>

      <div aria-label="Preview sections" className="ws-blog-tabs" role="tablist">
        <button
          aria-selected={tab === "preview"}
          className="ws-blog-tab"
          data-active={tab === "preview" ? "true" : "false"}
          onClick={() => setTab("preview")}
          role="tab"
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[15px]">
            article
          </span>
          Preview
        </button>
        <button
          aria-selected={tab === "sources"}
          className="ws-blog-tab"
          data-active={tab === "sources" ? "true" : "false"}
          onClick={() => setTab("sources")}
          role="tab"
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[15px]">
            library_books
          </span>
          Sources ({preview.sources.length})
        </button>
      </div>

      {tab === "sources" ? (
        <div className="ws-blog-preview-sources">
          <SourceStrip sources={preview.sources} />
        </div>
      ) : (
        <>
          {toc.length > 0 ? (
            <details className="ws-blog-toc">
              <summary className="ws-blog-toc-summary">
                <span aria-hidden="true" className="ws-icon text-[15px]">
                  list
                </span>
                Contents
              </summary>
              <ol className="ws-blog-toc-list">
                {toc.map((item) => (
                  <li data-level={item.level} key={item.id}>
                    <a href={`#${item.id}`}>{item.title}</a>
                  </li>
                ))}
              </ol>
            </details>
          ) : null}

          <article className="ws-blog-markdown">
            <ReactMarkdown
              components={{
                a: ({ children, href, ...props }) => (
                  <a href={href} rel="noopener noreferrer" target="_blank" {...props}>
                    {children}
                  </a>
                ),
                img: ({ alt, ...props }) => (
                  // Signed media URLs are short-lived and not known to next/image.
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    alt={alt ?? ""}
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    {...props}
                  />
                ),
              }}
              rehypePlugins={[rehypeSanitize, rehypeHeadingIds]}
              remarkPlugins={[remarkGfm]}
            >
              {markdown}
            </ReactMarkdown>
          </article>
        </>
      )}
    </div>
  );
}
