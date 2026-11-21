import React from "react";

import type { BlogSourceRecord } from "@/lib/api/blog";

import { isSafeHttpUrl } from "./blog-preview-model";

function domainInitial(domain: string): string {
  const cleaned = domain.replace(/^www\./, "").trim();
  return cleaned ? cleaned[0].toUpperCase() : "?";
}

export function SourceStrip({
  sources,
  emptyMessage = "No external sources were used for this article.",
}: {
  sources: BlogSourceRecord[];
  emptyMessage?: string;
}) {
  if (sources.length === 0) {
    return <p className="ws-blog-panel-empty">{emptyMessage}</p>;
  }

  return (
    <ul className="ws-blog-sources">
      {sources.map((source) => {
        const safe = isSafeHttpUrl(source.url);
        const domain = source.domain || source.url;
        return (
          <li className="ws-blog-source" key={source.id}>
            <span aria-hidden="true" className="ws-blog-source-mark">
              {domainInitial(domain)}
            </span>
            <div className="ws-blog-source-body">
              {safe ? (
                <a
                  className="ws-blog-source-title"
                  href={source.url}
                  rel="noopener noreferrer"
                  target="_blank"
                >
                  {source.title || domain}
                </a>
              ) : (
                <span className="ws-blog-source-title">{source.title || domain}</span>
              )}
              <span className="ws-blog-source-meta">
                {domain}
                {source.credibility ? ` · ${source.credibility} confidence` : ""}
                {source.published_at ? ` · ${source.published_at.slice(0, 10)}` : ""}
              </span>
              {source.snippet ? (
                <p className="ws-blog-source-snippet">{source.snippet}</p>
              ) : null}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
