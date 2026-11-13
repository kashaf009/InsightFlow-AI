"""One deterministic place for display formatting.

Values stay raw everywhere else. Dashboard insights, KPI cards, chart axes and
report text all call these helpers, so a number can never be rounded twice or
formatted with a different currency in two places.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from datetime import date

from ..schemas.analytics import MetricUnit, ResolvedRange

_CURRENCY_ASSUMPTION = re.compile(r"One currency token was detected:\s*([^\s.]+)")
_CODE_CURRENCY = re.compile(r"^[A-Z]{3}$")
_COMPACT_SUFFIXES = (
    (1_000_000_000_000, "T"),
    (1_000_000_000, "B"),
    (1_000_000, "M"),
    (1_000, "K"),
)
UNIT_LABELS: dict[MetricUnit, str] = {
    "currency": "Revenue",
    "currency_per_order": "Per order",
    "units": "Units",
    "orders": "Orders",
}


def resolve_currency(assumptions: Iterable[str]) -> str | None:
    """Return the single persisted currency token, or ``None`` when unspecified.

    The analytics engine records exactly one of these assumption strings, so the
    token is read from persisted data rather than guessed from column names.
    """

    for assumption in assumptions:
        match = _CURRENCY_ASSUMPTION.search(assumption)
        if match is not None:
            return match.group(1)
    return None


def _is_currency(unit: MetricUnit) -> bool:
    return unit in {"currency", "currency_per_order"}


def _amount(value: float, *, decimals: int) -> str:
    if not math.isfinite(value):
        return "unavailable"
    return f"{abs(value):,.{decimals}f}"


def _join_currency(token: str | None, amount: str, sign: str) -> str:
    if token is None:
        return f"-{amount}" if sign else amount
    if _CODE_CURRENCY.match(token):
        prefix = f"{token} "
    else:
        prefix = token
    return f"-{prefix}{amount}" if sign else f"{prefix}{amount}"


def format_value(
    value: float | None,
    unit: MetricUnit,
    *,
    currency: str | None = None,
    decimals: int = 2,
) -> str:
    """Format one metric value without a unit suffix."""

    if value is None or not math.isfinite(value):
        return "unavailable"
    if _is_currency(unit):
        return _join_currency(currency, _amount(value, decimals=decimals), value < 0)
    return f"{value:,.0f}" if math.isfinite(value) else "unavailable"


def format_with_unit(
    value: float | None,
    unit: MetricUnit,
    *,
    currency: str | None = None,
    decimals: int = 2,
) -> str:
    """Format one metric value with a short unit suffix."""

    if value is None or not math.isfinite(value):
        return "unavailable"
    if unit == "currency":
        return format_value(value, unit, currency=currency, decimals=decimals)
    if unit == "currency_per_order":
        return f"{format_value(value, unit, currency=currency, decimals=decimals)} per order"
    if unit == "units":
        return f"{value:,.0f} units"
    return f"{value:,.0f} orders"


def format_compact(
    value: float | None,
    unit: MetricUnit,
    *,
    currency: str | None = None,
) -> str:
    """Short axis-tick text: ``₹1.2M``, ``18.4K units``."""

    if value is None or not math.isfinite(value):
        return "—"
    absolute = abs(value)
    for threshold, suffix in _COMPACT_SUFFIXES:
        if absolute >= threshold:
            scaled = absolute / threshold
            text = f"{scaled:,.1f}".rstrip("0").rstrip(".")
            break
    else:
        if _is_currency(unit):
            return format_value(value, unit, currency=currency, decimals=0)
        return f"{value:,.0f}"
    sign = "-" if value < 0 else ""
    if _is_currency(unit):
        body = _join_currency(currency, text, False)
        return f"-{body}{suffix}" if sign else f"{body}{suffix}"
    return f"{sign}{text}{suffix}"


def format_percent(value: float | None, *, decimals: int = 1, signed: bool = False) -> str:
    """Format a percentage that is already expressed in percent points."""

    if value is None or not math.isfinite(value):
        return "—"
    prefix = "+" if signed and value > 0 else ""
    return f"{prefix}{value:,.{decimals}f}%"


def format_count(value: int | None) -> str:
    if value is None:
        return "—"
    return f"{value:,}"


def format_date(value: date | None) -> str:
    if value is None:
        return "—"
    return f"{value.day} {value.strftime('%b %Y')}"


def format_range(range_: ResolvedRange | None) -> str:
    """Human-readable persisted range, never including filters."""

    if range_ is None:
        return "Full dataset"
    if range_.kind == "full":
        return "Full dataset"
    if range_.start is not None and range_.end is not None:
        return f"{format_date(range_.start)} – {format_date(range_.end)}"
    if range_.start is not None:
        return f"From {format_date(range_.start)}"
    if range_.end is not None:
        return f"Through {format_date(range_.end)}"
    return "Full dataset"


def format_share(value: float | None, total: float | None) -> float | None:
    """Share of a positive total, expressed in percent."""

    if value is None or total is None or total <= 0:
        return None
    return value / total * 100


def direction_for(metric: str, change_percent: float | None) -> str:
    """Favourability is metric-specific; every supported metric improves upward."""

    if change_percent is None or not math.isfinite(change_percent):
        return "unknown"
    if abs(change_percent) < 0.05:
        return "flat"
    # All four supported metrics (revenue, AOV, orders, units) are volume/value
    # metrics where growth is the favourable direction.
    del metric  # kept for a future metric with inverted favourability
    return "improved" if change_percent > 0 else "declined"
