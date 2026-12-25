"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";

import type { BlogPreview } from "@/lib/api/blog";

import {
  blogMediaIdFromSrc,
  extractMarkdownToc,
  rehypeHeadingIds,
  resolvePreviewMarkdown,
} from "./blog-preview-model";
import { SourceStrip } from "./SourceStrip";

type PreviewTab = "preview" | "sources";

export function BlogPreview({
  preview,
  isLoading,
  isRefreshing = false,
  error,
  onRetry,
  onImageRefresh,
  liveStage = null,
}: {
  preview: BlogPreview | null;
  isLoading: boolean;
  isRefreshing?: boolean;
  error: string | null;
  onRetry: () => void;
  onImageRefresh?: () => Promise<void> | void;
  /** Current graph step, shown beside the live badge while the draft streams. */
  liveStage?: string | null;
}) {
  const [tab, setTab] = useState<PreviewTab>("preview");
  const [showJump, setShowJump] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const imageRefreshRef = useRef<Promise<void> | null>(null);
  const retriedImagesRef = useRef<Set<string>>(new Set());
  const [loadedImages, setLoadedImages] = useState<Set<string>>(new Set());

  const markdown = useMemo(
    () => (preview ? resolvePreviewMarkdown(preview.markdown, preview.images) : ""),
    [preview],
  );
  const toc = useMemo(() => extractMarkdownToc(markdown), [markdown]);
  const isLive = preview?.is_partial === true;

  useEffect(() => {
    retriedImagesRef.current.clear();
    setLoadedImages(new Set());
  }, [preview?.document_id, preview?.etag, preview?.version]);

  const requestImageRefresh = useCallback(() => {
    if (!onImageRefresh) return;
    if (!imageRefreshRef.current) {
      imageRefreshRef.current = Promise.resolve(onImageRefresh()).finally(() => {
        imageRefreshRef.current = null;
      });
    }
    return imageRefreshRef.current;
  }, [onImageRefresh]);

  // A live build grows at the bottom. Keep the reader's position stable and
  // offer a jump control instead of yanking the pane while they read.
  useEffect(() => {
    const scroller = rootRef.current?.parentElement;
    if (!scroller) return;
    const update = () => {
      const distance = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight;
      setShowJump(isLive && distance > 200);
    };
    update();
    scroller.addEventListener("scroll", update, { passive: true });
    return () => scroller.removeEventListener("scroll", update);
  }, [isLive, markdown]);

  const jumpToLatest = () => {
    const scroller = rootRef.current?.parentElement;
    scroller?.scrollTo({ top: scroller.scrollHeight, behavior: "smooth" });
  };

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
    <div className="ws-blog-preview-body" data-blog-reveal ref={rootRef}>
      <div className="ws-blog-preview-meta !px-4 !pb-3 !pt-5">
        {isLive ? (
          <div className="flex flex-wrap items-center gap-2" data-blog-live>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300/30 bg-amber-300/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-amber-200">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-300"
              />
              Live build
            </span>
            <span className="min-w-0 truncate text-[11px] text-blog-mist">
              {liveStage?.trim() || "Writing the article"}
            </span>
          </div>
        ) : null}
        <span className="ws-blog-preview-version !text-blog-glow">
          Version {preview.version}
        </span>
        <h3 className="ws-blog-preview-title font-display !text-[23px] !font-medium !leading-tight !text-[#f6fbff]">
          {preview.title}
        </h3>
        <p className="ws-blog-preview-stats !text-[11.5px] !text-blog-mist">
          {isLive ? "Building · " : ""}
          {preview.word_count.toLocaleString()} words · {preview.reading_time_minutes} min
          read · {preview.sources.length} source
          {preview.sources.length === 1 ? "" : "s"}
          {isRefreshing ? " · Updating" : ""}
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
          {isLive && !markdown.trim() ? (
            <div className="ws-blog-preview-state" aria-live="polite">
              <span aria-hidden="true" className="ws-blog-spinner" />
              <p className="ws-blog-preview-message">Preparing the outline…</p>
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
                    img: ({ alt, src, ...props }) => {
                      const mediaId = blogMediaIdFromSrc(
                        typeof src === "string" ? src : undefined,
                      );
                      const resolvedSrc =
                        typeof src === "string" && src.startsWith("blog-media://")
                          ? undefined
                          : src;
                      const imageSrc =
                        typeof resolvedSrc === "string" ? resolvedSrc : undefined;
                      const imageMeta = mediaId
                        ? preview?.images.find((image) => image.id === mediaId)
                        : undefined;
                      const isLoaded = imageSrc ? loadedImages.has(imageSrc) : false;
                      const aspectRatio =
                        imageMeta?.width && imageMeta?.height
                          ? `${imageMeta.width} / ${imageMeta.height}`
                          : undefined;
                      if (!imageSrc) {
                        void requestImageRefresh();
                        return (
                          <span
                            className="relative my-4 block overflow-hidden rounded-xl border border-blog-glow/20 bg-blog-deep/30"
                            style={aspectRatio ? { aspectRatio } : undefined}
                          >
                            {imageMeta?.placeholder_data_url ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                alt=""
                                aria-hidden="true"
                                className="absolute inset-0 h-full w-full scale-[1.03] object-cover blur-md"
                                src={imageMeta.placeholder_data_url}
                              />
                            ) : (
                              <span className="absolute inset-0 animate-pulse bg-blog-deep/50" />
                            )}
                            <span className="relative flex min-h-[160px] items-center justify-center px-4 py-6 text-[12px] text-blog-mist">
                              Refreshing image…
                            </span>
                          </span>
                        );
                      }
                      return (
                        <span
                          className="relative my-4 block overflow-hidden rounded-xl border border-blog-glow/20 bg-blog-deep/30"
                          style={aspectRatio ? { aspectRatio } : undefined}
                        >
                          {imageMeta?.placeholder_data_url ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              alt=""
                              aria-hidden="true"
                              className={`absolute inset-0 h-full w-full scale-[1.03] object-cover blur-md transition-opacity duration-300 ${isLoaded ? "opacity-0" : "opacity-100"}`}
                              src={imageMeta.placeholder_data_url}
                            />
                          ) : !isLoaded ? (
                            <span className="absolute inset-0 animate-pulse bg-blog-deep/50" />
                          ) : null}
                          {/* Signed media URLs are short-lived and not known to next/image. */}
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            alt={alt ?? ""}
                            className={`relative block h-full w-full object-cover transition-opacity duration-300 ${isLoaded ? "opacity-100" : "opacity-0"}`}
                            decoding="async"
                            height={imageMeta?.height ?? undefined}
                            loading="eager"
                            fetchPriority="high"
                            referrerPolicy="no-referrer"
                            src={imageSrc}
                            width={imageMeta?.width ?? undefined}
                            onLoad={() => {
                              setLoadedImages((current) => {
                                if (current.has(imageSrc)) return current;
                                const next = new Set(current);
                                next.add(imageSrc);
                                return next;
                              });
                            }}
                            onError={() => {
                              if (!mediaId) return;
                              if (retriedImagesRef.current.has(mediaId)) return;
                              retriedImagesRef.current.add(mediaId);
                              void requestImageRefresh();
                            }}
                            {...props}
                          />
                        </span>
                      );
                    },
                  }}
                  rehypePlugins={[rehypeSanitize, rehypeHeadingIds]}
                  remarkPlugins={[remarkGfm]}
                >
                  {markdown}
                </ReactMarkdown>
              </article>

              {showJump ? (
                <div className="sticky bottom-3 z-10 flex justify-center px-4 pb-3">
                  <button
                    className="inline-flex items-center gap-1.5 rounded-full border border-blog-glow/30 bg-blog-deep/90 px-3.5 py-2 text-[12px] font-semibold text-blog-glow shadow-[0_10px_30px_rgba(2,10,26,0.5)] backdrop-blur transition-colors hover:bg-blog-ocean/90"
                    onClick={jumpToLatest}
                    type="button"
                  >
                    <span aria-hidden="true" className="ws-icon text-[15px]">
                      arrow_downward
                    </span>
                    Jump to latest
                  </button>
                </div>
              ) : null}
            </>
          )}
        </>
      )}
    </div>
  );
}
