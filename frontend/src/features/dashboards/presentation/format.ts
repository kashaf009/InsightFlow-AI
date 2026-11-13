import type { MetricUnit } from "@/lib/api/metrics";

const CURRENCY_UNITS: MetricUnit[] = ["currency", "currency_per_order"];

function isCurrency(unit: MetricUnit): boolean {
  return CURRENCY_UNITS.includes(unit);
}

function tokenPrefix(currency: string | null | undefined): string {
  if (!currency) return "";
  return /^[A-Z]{3}$/.test(currency) ? `${currency} ` : currency;
}

/** Full precision for tooltips and tables; the server already formatted the
 * canonical display strings, so this is only for chart interactions. */
export function formatChartValue(
  value: number | null | undefined,
  unit: MetricUnit,
  currency: string | null | undefined,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (isCurrency(unit)) {
    const amount = Math.abs(value).toLocaleString("en-US", {
      maximumFractionDigits: 2,
      minimumFractionDigits: 2,
    });
    return `${value < 0 ? "-" : ""}${tokenPrefix(currency)}${amount}`;
  }
  return Math.round(value).toLocaleString("en-US");
}

export function formatChartCompact(
  value: number | null | undefined,
  unit: MetricUnit,
  currency: string | null | undefined,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const compact = Math.abs(value).toLocaleString("en-US", {
    maximumFractionDigits: 1,
    notation: "compact",
  });
  if (isCurrency(unit)) {
    return `${value < 0 ? "-" : ""}${tokenPrefix(currency)}${compact}`;
  }
  return `${value < 0 ? "-" : ""}${compact}`;
}

export function formatPercent(
  value: number | null | undefined,
  { signed = false, decimals = 1 }: { signed?: boolean; decimals?: number } = {},
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const prefix = signed && value > 0 ? "+" : "";
  return `${prefix}${value.toFixed(decimals)}%`;
}

export function deltaTone(direction: string): {
  text: string;
  border: string;
  background: string;
} {
  if (direction === "improved") {
    return {
      background: "rgba(52, 211, 153, 0.12)",
      border: "rgba(52, 211, 153, 0.4)",
      text: "#6ee7b7",
    };
  }
  if (direction === "declined") {
    return {
      background: "rgba(251, 113, 133, 0.12)",
      border: "rgba(251, 113, 133, 0.4)",
      text: "#fda4af",
    };
  }
  return {
    background: "rgba(147, 170, 200, 0.12)",
    border: "rgba(147, 170, 200, 0.32)",
    text: "#b6c9e2",
  };
}

export function severityLabel(severity: string): string {
  switch (severity) {
    case "positive":
      return "Opportunity";
    case "negative":
      return "Watch";
    case "risk":
      return "Risk";
    case "caution":
      return "Caution";
    default:
      return "Signal";
  }
}
