"use client";

import React, { useMemo, useState } from "react";

/**
 * Quality warnings are advisory: the article is still usable. They appear as a
 * dismissible banner rather than a blocking error so export stays available.
 */
export function BlogWarningsBanner({ warnings }: { warnings: string[] }) {
  const [dismissed, setDismissed] = useState(false);
  const visible = useMemo(
    () => warnings.filter((warning) => typeof warning === "string" && warning.trim()),
    [warnings],
  );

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
        {visible.map((warning, index) => (
          <li key={`${index}-${warning}`}>{warning}</li>
        ))}
      </ul>
    </aside>
  );
}
