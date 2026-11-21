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
      <div
        className="ws-blog-preview-state !rounded-2xl !border !border-red-300/20 !bg-red-950/10"
        data-blog-reveal
        role="alert"
      >
        <span aria-hidden="true" className="ws-icon text-[22px] text-[#fca5a5]">
          error
        </span>
        <p className="ws-blog-preview-message">{error}</p>
        <button
          className="ws-btn3d ws-btn3d--ghost !gap-2 !rounded-xl !px-3.5 !py-2 text-[12.5px] font-semibold"
          data-blog-magnetic
          onClick={onRetry}
          type="button"
        >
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
      <div
        className="ws-blog-preview-state !rounded-2xl !border !border-blog-glow/12 !bg-blog-deep/30"
        data-blog-reveal
      >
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
    <div className="ws-blog-preview-body" data-blog-reveal>
      <div className="ws-blog-preview-meta !px-4 !pb-3 !pt-5">
        <span className="ws-blog-preview-version !text-blog-glow">
          Version {preview.version}
        </span>
        <h3 className="ws-blog-preview-title font-display !text-[23px] !font-medium !leading-tight !text-[#f6fbff]">
          {preview.title}
        </h3>
        <p className="ws-blog-preview-stats !text-[11.5px] !text-blog-mist">
          {preview.word_count.toLocaleString()} words · {preview.reading_time_minutes} min
          read · {preview.sources.length} source
          {preview.sources.length === 1 ? "" : "s"}
        </p>
      </div>

      <div
        aria-label="Preview sections"
        className="ws-blog-tabs !gap-1 !border-b !border-blog-glow/10 !px-3"
        role="tablist"
      >
        <button
          aria-selected={tab === "preview"}
          className="ws-blog-tab !rounded-t-lg !px-3 !py-2.5 text-[12px] font-semibold"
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
          className="ws-blog-tab !rounded-t-lg !px-3 !py-2.5 text-[12px] font-semibold"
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
            <details className="ws-blog-toc !rounded-xl !border !border-blog-glow/12 !bg-blog-deep/50">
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

          <article className="ws-blog-markdown font-sans text-[13.5px] leading-[1.75] text-[#cadbee] [&_a]:text-blog-glow [&_blockquote]:border-l-blog-aqua [&_h1]:font-display [&_h1]:font-normal [&_h1]:text-[27px] [&_h1]:text-blog-foam [&_h2]:font-display [&_h2]:font-normal [&_h2]:text-[22px] [&_h2]:text-blog-foam [&_h3]:font-display [&_h3]:font-normal [&_h3]:text-[18px] [&_h3]:text-blog-foam [&_img]:rounded-xl [&_img]:border [&_img]:border-blog-glow/20 [&_img]:shadow-[0_16px_40px_rgba(2,10,26,0.36)]">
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
