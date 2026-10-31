import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { WidgetDraft, WidgetPreview } from "./dashboard-model";
import { WidgetPreviewBody, WidgetPreviewCard } from "./DashboardWidgetPreview";

const preview: WidgetPreview = {
  assumptions: ["Returns are net-included."],
  available: true,
  comparison: null,
  groups: null,
  metrics: [
    {
      available: true,
      metric: "revenue",
      reason: null,
      reason_code: null,
      unit: "currency",
      value: 865.5,
    },
  ],
  reason: null,
  reasonCode: null,
  series: null,
  unit: "currency",
  warnings: [
    { code: "NEGATIVE_VALUES", count: 2, message: "2 negative values were kept." },
  ],
};

const widget: WidgetDraft = {
  id: "revenue-kpi",
  metric: "revenue",
  preview,
  resultId: "result-1",
  title: "Revenue",
  type: "kpi",
};

describe("dashboard widget preview", () => {
  it("renders the stored value and stored warnings", () => {
    const markup = renderToStaticMarkup(
      React.createElement(WidgetPreviewBody, {
        metric: "revenue",
        preview,
        type: "kpi",
      }),
    );

    expect(markup).toContain("$865.50");
    expect(markup).toContain("NEGATIVE_VALUES");
    expect(markup).toContain("2 negative values were kept.");
  });

  it("renders a stored unavailable reason and no invented number", () => {
    const markup = renderToStaticMarkup(
      React.createElement(WidgetPreviewBody, {
        metric: "units_sold",
        preview: {
          ...preview,
          available: false,
          metrics: [
            {
              available: false,
              metric: "units_sold",
              reason: "The quantity column is not mapped.",
              reason_code: "MISSING_FIELDS",
              unit: "units",
              value: null,
            },
          ],
          reason: "The quantity column is not mapped.",
          reasonCode: "MISSING_FIELDS",
          unit: "units",
        },
        type: "kpi",
      }),
    );

    expect(markup).toContain("MISSING_FIELDS");
    expect(markup).toContain("The quantity column is not mapped.");
    expect(markup).not.toContain("$0.00");
  });

  it("exposes a view-as-table toggle for charts", () => {
    const markup = renderToStaticMarkup(
      React.createElement(WidgetPreviewBody, {
        metric: "revenue",
        preview: {
          ...preview,
          metrics: null,
          series: {
            buckets: [
              { end: "2026-01-31", start: "2026-01-01", value: 400 },
              { end: "2026-02-28", start: "2026-02-01", value: 465.5 },
            ],
            granularity: "month",
            metric: "revenue",
          },
        },
        type: "line",
      }),
    );

    expect(markup).toContain("<details");
    expect(markup).toContain("View series as table");
    expect(markup).toContain("Jan 1, 2026");
  });

  it("renders keyboard move and remove controls on a widget card", () => {
    const markup = renderToStaticMarkup(
      React.createElement(WidgetPreviewCard, {
        index: 0,
        onMoveDown: () => undefined,
        onMoveUp: () => undefined,
        onRemove: () => undefined,
        total: 2,
        widget,
      }),
    );

    expect(markup).toContain('aria-label="Move Revenue up"');
    expect(markup).toContain('aria-label="Move Revenue down"');
    expect(markup).toContain('aria-label="Remove Revenue"');
    expect(markup).toContain("Stored result result-1");
    expect(markup).toContain("disabled");
  });
});
