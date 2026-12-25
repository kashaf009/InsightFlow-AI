"use client";

import React, { useMemo, useState } from "react";

import { formatBlogWarnings } from "./blog-warning-model";

/**
 * Quality warnings are advisory: the article is still usable. They appear as a
 * dismissible banner rather than a blocking error so export stays available.
 * Raw backend codes are mapped to reader-safe notes before display.
 */
export function BlogWarningsBanner({ warnings }: { warnings: string[] }) {
  const [dismissed, setDismissed] = useState(false);
  const visible = useMemo(() => formatBlogWarnings(warnings), [warnings]);

  if (dismissed || visible.length === 0) return null;

  return (
    <aside aria-label="Article generation notes" className="ws-blog-warnings">
      <div className="ws-blog-warnings-head">
        <span aria-hidden="true" className="ws-icon text-[16px]">
          report_problem
        </span>
        <span className="ws-blog-warnings-title">
          Generation notes ({visible.length})
        </span>
        <button
          aria-label="Dismiss generation notes"
          className="ws-blog-warnings-dismiss"
          onClick={() => setDismissed(true)}
          type="button"
        >
          <span aria-hidden="true" className="ws-icon text-[15px]">
            close
          </span>
        </button>
      </div>
      <ul className="ws-blog-warnings-list">
        {visible.map((warning) => (
          <li
            key={warning.code}
            title={warning.code !== warning.message ? warning.code : undefined}
          >
            {warning.message}
          </li>
        ))}
      </ul>
    </aside>
  );
}
