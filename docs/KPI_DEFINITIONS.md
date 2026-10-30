# KPI definitions

**Metric version:** `1.0`

This document is the source of truth for every deterministic sales metric in
InsightFlow AI. The analytics service must implement these formulas exactly; the
language model may describe results but never computes or changes a value.

Every persisted result carries `metric_version`, the dataset version it read, the
resolved date range, the anchor date, the applied filters, the returns policy, and
the assumptions that were in force.

## 1. Inputs and data rules

- Analytics reads one immutable dataset version. The default is the latest
  version; an explicit `version_id` overrides it. Raw version 1 is never modified.
- Metrics use only the owner-confirmed column mapping. A missing mapped field makes
  the dependent metric unavailable; it is never guessed from a similar column.
- Duplicate rows are preserved. De-duplication is a cleaning operation with its own
  audit trail, not an analytics side effect. A duplicate warning is reported.
- Text values from CSV materialization and native values from Excel cleaning go
  through the same coercion rules below.
- Values that cannot be parsed are excluded from the affected metric and counted in
  warnings. They are never silently replaced with zero.
- The MVP analyses a single table and a single currency. There are no joins, taxes,
  shipping adjustments, currency conversion, or timezone conversions.

### 1.1 Number parsing

Accepted forms, after trimming whitespace:

| Form | Example | Value |
|---|---|---|
| Plain decimal | `1234.56` | 1234.56 |
| Sign | `-1234.56`, `+12` | -1234.56, 12 |
| Grouped thousands | `1,234.56` | 1234.56 |
| Accounting negative | `(1,234.56)` | -1234.56 |
| Currency prefix/suffix | `$1,234.56`, `1234.56 EUR` | 1234.56 |
| Native integer/float/Decimal | `12`, `12.5` | 12, 12.5 |

Only a dot is a decimal separator. A comma is a thousands separator and is accepted
only in correctly grouped positions. Anything else is unparseable and excluded.

### 1.2 Currency tokens

A currency token is a leading or trailing currency symbol from
`$ € £ ¥ ₹ ₩ ₦ ₽` (including `R$`) or a three-letter uppercase ISO code such as
`USD`, `EUR`, or `GBP`.

- Zero distinct tokens in the revenue basis: `currency_status = "unspecified"`.
- Exactly one distinct token: `currency_status = "single"` and the raw token is
  returned. Symbols are not mapped to a country (for example `$` is not assumed to
  be USD).
- More than one distinct token: `currency_status = "mixed"`. Revenue and average
  order value are unavailable with reason code `MIXED_CURRENCY`. Units sold and
  order count still return. Totals are never converted or summed across currencies.

### 1.3 Date parsing

Dates are calendar dates with no timezone conversion. Accepted inputs:

- Native `date` or `datetime` values (the date part is used).
- `YYYY-MM-DD`, `YYYY/MM/DD`.
- `MM/DD/YYYY` before `DD/MM/YYYY` (the same fixed order the profiler uses).
- ISO date-times with `T` or a space, optional fractional seconds, and an optional
  `Z` or offset (the date part in the written value is used).

A date that matches none of these is unparseable: the row is excluded from
date-bounded calculations and counted in warnings. Mixed formats inside one column
are allowed as long as each value parses; the applied order is fixed and documented.
Empty dates are counted as `MISSING_DATE_VALUES` and unparseable dates as
`UNPARSEABLE_DATE_VALUES` in dataset-level warnings.

## 2. Field resolution

| Metric | Required mapped fields | Fallback |
|---|---|---|
| Revenue | `revenue` | `quantity` and `unit_price` |
| Units sold | `quantity` | none |
| Order count | `order_id` | none |
| Average order value | Revenue basis and `order_id` | none |

If `revenue` is mapped but a row's revenue value is empty, that row contributes
nothing to revenue. It is **not** recomputed from quantity and unit price, because
mixing two bases in one total would be undisclosed. The fallback applies only when
`revenue` is not mapped at all.

## 3. KPI formulas (v1)

All arithmetic uses `Decimal` and rounds half-up at the end.

### 3.1 Revenue

```
revenue = sum(parsed revenue value)                     when revenue is mapped
revenue = sum(quantity * unit_price)                    otherwise
```

- Required: `revenue`, or `quantity` and `unit_price`.
- Unit: currency.
- Negative revenue values are included under the default `net` policy.
- Rows with unparseable revenue are excluded and counted.

### 3.2 Units sold

```
units_sold = sum(parsed quantity value)
```

- Required: `quantity`.
- Unit: units.
- Negative quantities are included under the default `net` policy.

### 3.3 Order count

```
order_count = count(distinct non-empty order_id)
```

- Required: `order_id`.
- Unit: orders.
- Rows with an empty order ID are excluded from the distinct count and counted in
  warnings. Duplicate order IDs across rows count once.

### 3.4 Average order value (AOV)

```
average_order_value = revenue / order_count
```

- Required: the revenue basis and `order_id`.
- Unit: currency per order.
- Undefined when `order_count = 0`: value is `null` with reason `ZERO_ORDERS`.

## 4. Returns, refunds and cancelled orders

Policy values:

- `net` (default): include negative revenue and negative quantity rows in totals.
- `exclude`: exclude any row with negative revenue when a revenue basis is
  available, otherwise any row with negative quantity, from **all** metrics in the
  query, including order count and AOV. The excluded row count is reported.

The policy is recorded in `assumptions` and the request echoes the effective value.
Counts of negative revenue rows, negative quantity rows, and zero-revenue rows are
reported as warnings under either policy.

Cancelled orders cannot be detected in v1 because the canonical mapping has no
status field. The service does not infer cancellation from zero or negative values;
the limitation is stated in every result's assumptions when an order ID is used.

## 5. Periods

### 5.1 Absolute ranges

`start` and `end` are inclusive calendar dates and must satisfy `start <= end`.

### 5.2 Relative ranges

A relative range is anchored to the dataset's maximum valid date (`anchor_date`),
which is returned in every response.

| Unit | Start | End |
|---|---|---|
| `day` | anchor - (count - 1) days | anchor |
| `week` | Monday of the anchor week - (count - 1) weeks | anchor |
| `month` | first day of the month (count - 1) months before the anchor month | anchor |
| `quarter` | first day of the quarter (count - 1) quarters before the anchor quarter | anchor |
| `year` | January 1 of (anchor year - (count - 1)) | anchor |

`count` is between 1 and 120. An optional `offset` (0-120) shifts the whole window
back by `offset * unit`; for example, `count = 6, unit = "month", offset = 6` is the
six months before the last six months.

If no range is supplied, the full dataset range (`min(date)` to `max(date)`) is used.

When a dataset has no parseable date at all, the full range still covers every row
and `anchor_date`, `date_range.start` and `date_range.end` are `null`. Relative
ranges and time series then fail with `INVALID_PERIODS` because they need a date
anchor.

### 5.3 Comparison periods

Period A is the earlier period and period B the later period. Each may be absolute
or relative. Periods must not overlap unless `allow_overlap = true`; an overlapping
request is rejected with `INVALID_PERIODS` rather than silently reinterpreted. A
period with no valid dates is allowed and returns an empty result.

## 6. Percent change

```
change_percent = (B - A) / A * 100
```

When `A = 0`, `change_percent` is `null` with reason `ZERO_BASELINE`. It is never
reported as infinity or 100%.

## 7. Grouping and time series

- Supported dimensions: `category`, `product`, `region` (mapped fields only).
- Supported metrics for grouping: revenue, units sold, order count, AOV.
- Groups are ordered by metric value descending, then group name ascending. The top
  20 groups are returned and the remainder is summed into one `__other__` group with
  the number of folded groups.
- Time series granularity: `day`, `week` (Monday start), or `month`.
- A time series is bounded to 500 buckets; a larger request is rejected with
  `RANGE_TOO_LARGE`.
- Buckets include empty periods so a trend never hides a gap: additive metrics
  report `0`, and AOV reports `null` because there are no orders.

## 8. Contribution

For each group:

```
delta = B_group - A_group
contribution_percent = delta / total_delta * 100
total_delta = B_total - A_total
```

- Contribution percentages are suppressed when
  `|total_delta| <= max(0.01, 0.01 * |A_total|)`. The response then reports
  `contribution_suppressed = true`, the threshold, and absolute deltas only.
- When contribution is available, percentages are rounded to two decimals and may
  not sum to exactly 100 because of rounding; the response includes the unrounded
  total delta so the values can be verified.
- `status` is `existing`, `new` (zero or absent in period A), or `vanished` (zero or
  absent in period B). New and vanished groups are always listed explicitly. Their
  contribution is computed from the delta when the total delta is usable; their own
  percent change follows the zero-baseline rule.
- Groups present in neither period are omitted.

## 9. Missing data and unavailability

A metric is returned as `available: false` with a reason code and a message, never
as zero, when:

| Reason code | Meaning |
|---|---|
| `MISSING_FIELDS` | The mapping lacks the required field(s). |
| `MIXED_CURRENCY` | Revenue/price values use more than one currency token. |
| `ZERO_ORDERS` | AOV is undefined because the period has no distinct orders. |
| `INVALID_VALUES` | Every value needed by the metric was unparseable. |

The response also lists `missing_fields` once, independent of the metric list.

## 10. Rounding and serialization

- Currency values and AOV: 2 decimal places, `ROUND_HALF_UP`.
- Units sold: 2 decimal places (quantities may be fractional).
- Order count: integer.
- Percentages and contribution: 2 decimal places.
- Internal arithmetic keeps full `Decimal` precision; rounding happens once at the
  boundary. JSON emits numbers, not strings.
- Identical bytes, mapping, request and metric version produce identical values.

## 11. Out of scope for v1

- Cancelled-order status, refund flags, tax, shipping, discounts, and currency
  conversion.
- Multi-table joins and external connectors.
- Forecasting, attribution, and causal claims.
- Automatic outlier removal. Outliers are described by profiling and may be removed
  only through an approved cleaning plan.

## 12. Change policy

A formula or policy change requires a new `metric_version`. Existing persisted
results keep the version they were computed with and are never rewritten.
