from datetime import date
from io import BytesIO

import pyarrow as pa
import pyarrow.parquet as pq
from app.services.profile import profile_parquet, profile_table

from phase3_fixtures import PHASE3_EXPECTED_PROFILE, phase3_sales_parquet_bytes


def parquet_bytes(table: pa.Table) -> bytes:
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    return output.getvalue()


def test_profile_reports_dimensions_missingness_duplicates_and_summaries() -> None:
    table = pa.table(
        {
            "order_id": ["A-1", "A-1", "B-2", "C-3", None],
            "revenue": [10, 20, 30, 40, 100],
            "segment": ["SMB", "SMB", "Enterprise", "SMB", ""],
        }
    )

    profile = profile_table(table)

    assert profile.row_count == 5
    assert profile.column_count == 3
    assert profile.missing_value_count == 2
    assert profile.missing_value_percent == 13.3333
    assert profile.duplicate_row_count == 0

    order_id, revenue, segment = profile.columns
    assert order_id.inferred_type == "string"
    assert order_id.missing_count == 1
    assert order_id.distinct_count == 3
    assert order_id.categorical_summary is not None
    assert order_id.categorical_summary.top_values[0].value == "A-1"
    assert order_id.categorical_summary.top_values[0].count == 2

    assert revenue.inferred_type == "integer"
    assert revenue.numeric_summary is not None
    assert revenue.numeric_summary.minimum == 10
    assert revenue.numeric_summary.maximum == 100
    assert revenue.numeric_summary.mean == 40
    assert revenue.numeric_summary.percentile_25 == 20
    assert revenue.numeric_summary.median == 30
    assert revenue.numeric_summary.percentile_75 == 40
    assert any(anomaly.kind == "outlier_values" for anomaly in revenue.anomalies)

    assert segment.inferred_type == "string"
    assert segment.missing_count == 1
    assert segment.categorical_summary is not None
    assert segment.categorical_summary.distinct_count == 2


def test_profile_detects_conversion_failures_as_anomalies() -> None:
    table = pa.table(
        {
            "amount": ["10.5", "20", "not-a-number", "-5"],
            "closed_at": ["2026-01-01", "2026-01-02", "not-a-date", "2026-01-04"],
        }
    )

    profile = profile_table(table)

    amount, closed_at = profile.columns
    assert amount.inferred_type == "string"
    assert amount.numeric_summary is None
    assert [(item.kind, item.count) for item in amount.anomalies] == [
        ("number_conversion_failure", 1)
    ]
    assert closed_at.inferred_type == "string"
    assert [(item.kind, item.count) for item in closed_at.anomalies] == [
        ("date_conversion_failure", 1)
    ]


def test_profile_infers_numeric_and_date_like_text_without_rewriting_values() -> None:
    profile = profile_table(
        pa.table(
            {
                "amount": ["10.5", "20", "30.25"],
                "closed_at": ["2026-01-01", "2026-01-02", "2026-01-03"],
            }
        )
    )

    amount, closed_at = profile.columns
    assert amount.inferred_type == "number"
    assert amount.numeric_summary is not None
    assert amount.numeric_summary.mean == 20.25
    assert closed_at.inferred_type == "date"
    assert closed_at.categorical_summary is None


def test_profile_preserves_source_order_and_is_deterministic() -> None:
    source_table = pa.table(
        {
            "count": [1, 2, 3],
            "active": [True, False, True],
            "closed_on": [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)],
        }
    )
    source = parquet_bytes(source_table)
    original_source = source

    first = profile_parquet(source)
    second = profile_parquet(source)

    assert first.model_dump(mode="json", by_alias=True) == second.model_dump(
        mode="json", by_alias=True
    )
    assert [column.name for column in first.columns] == ["count", "active", "closed_on"]
    assert [column.inferred_type for column in first.columns] == ["integer", "boolean", "date"]
    assert source == original_source


def test_profile_counts_repeated_rows_and_handles_empty_tables() -> None:
    repeated = pa.table(
        {
            "name": ["same", "same", "different"],
            "value": [1, 1, 2],
        }
    )

    repeated_profile = profile_table(repeated)
    assert repeated_profile.duplicate_row_count == 1

    empty_profile = profile_table(pa.table({"name": pa.array([], type=pa.string())}))
    assert empty_profile.row_count == 0
    assert empty_profile.missing_value_count == 0
    assert empty_profile.missing_value_percent == 0
    assert empty_profile.columns[0].inferred_type == "empty"
    assert empty_profile.columns[0].anomalies == []


def test_phase3_sales_fixture_matches_hand_calculated_profile() -> None:
    source = phase3_sales_parquet_bytes()
    original_source = bytes(source)

    profile = profile_parquet(source)

    assert profile.model_dump(mode="json", by_alias=True) == PHASE3_EXPECTED_PROFILE
    assert profile_parquet(source).model_dump(mode="json", by_alias=True) == (
        PHASE3_EXPECTED_PROFILE
    )
    assert source == original_source
