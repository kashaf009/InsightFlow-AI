from __future__ import annotations

from io import BytesIO

import pyarrow as pa
import pyarrow.parquet as pq

PHASE3_SALES_CSV = (
    b"order_id,amount,segment,closed_at\n"
    b"A-1,10,SMB,2026-01-01\n"
    b"A-1,10,SMB,2026-01-01\n"
    b"B-2,20,Enterprise,2026-01-02\n"
    b"C-3,100,SMB,2026-01-03\n"
    b"D-4,-5,SMB,not-a-date\n"
    b"E-5,,,2026-01-05\n"
)

PHASE3_EXPECTED_PROFILE = {
    "profile_version": "1.0",
    "row_count": 6,
    "column_count": 4,
    "missing_value_count": 2,
    "missing_value_percent": 8.3333,
    "duplicate_row_count": 1,
    "columns": [
        {
            "name": "order_id",
            "position": 1,
            "inferred_type": "string",
            "non_null_count": 6,
            "missing_count": 0,
            "missing_percent": 0.0,
            "distinct_count": 5,
            "numeric_summary": None,
            "categorical_summary": {
                "distinct_count": 5,
                "top_values": [
                    {"value": "A-1", "count": 2},
                    {"value": "B-2", "count": 1},
                    {"value": "C-3", "count": 1},
                    {"value": "D-4", "count": 1},
                    {"value": "E-5", "count": 1},
                ],
            },
            "anomalies": [],
        },
        {
            "name": "amount",
            "position": 2,
            "inferred_type": "integer",
            "non_null_count": 5,
            "missing_count": 1,
            "missing_percent": 16.6667,
            "distinct_count": 4,
            "numeric_summary": {
                "minimum": -5.0,
                "maximum": 100.0,
                "mean": 27.0,
                "median": 10.0,
                "p25": 10.0,
                "p75": 20.0,
            },
            "categorical_summary": None,
            "anomalies": [
                {
                    "column": "amount",
                    "kind": "negative_values",
                    "count": 1,
                    "message": "Negative numeric values were detected; review their meaning.",
                },
                {
                    "column": "amount",
                    "kind": "outlier_values",
                    "count": 1,
                    "message": "Values outside the interquartile range were detected for review.",
                },
            ],
        },
        {
            "name": "segment",
            "position": 3,
            "inferred_type": "string",
            "non_null_count": 5,
            "missing_count": 1,
            "missing_percent": 16.6667,
            "distinct_count": 2,
            "numeric_summary": None,
            "categorical_summary": {
                "distinct_count": 2,
                "top_values": [
                    {"value": "SMB", "count": 4},
                    {"value": "Enterprise", "count": 1},
                ],
            },
            "anomalies": [],
        },
        {
            "name": "closed_at",
            "position": 4,
            "inferred_type": "string",
            "non_null_count": 6,
            "missing_count": 0,
            "missing_percent": 0.0,
            "distinct_count": 5,
            "numeric_summary": None,
            "categorical_summary": {
                "distinct_count": 5,
                "top_values": [
                    {"value": "2026-01-01", "count": 2},
                    {"value": "2026-01-02", "count": 1},
                    {"value": "2026-01-03", "count": 1},
                    {"value": "2026-01-05", "count": 1},
                    {"value": "not-a-date", "count": 1},
                ],
            },
            "anomalies": [
                {
                    "column": "closed_at",
                    "kind": "date_conversion_failure",
                    "count": 1,
                    "message": (
                        "Some values resemble dates but could not be converted consistently."
                    ),
                }
            ],
        },
    ],
    "anomalies": [
        {
            "column": "amount",
            "kind": "negative_values",
            "count": 1,
            "message": "Negative numeric values were detected; review their meaning.",
        },
        {
            "column": "amount",
            "kind": "outlier_values",
            "count": 1,
            "message": "Values outside the interquartile range were detected for review.",
        },
        {
            "column": "closed_at",
            "kind": "date_conversion_failure",
            "count": 1,
            "message": "Some values resemble dates but could not be converted consistently.",
        },
    ],
}

PHASE3_EXPECTED_PREVIEW_ROWS = [
    {"order_id": "A-1", "amount": "10", "segment": "SMB", "closed_at": "2026-01-01"},
    {"order_id": "A-1", "amount": "10", "segment": "SMB", "closed_at": "2026-01-01"},
    {"order_id": "B-2", "amount": "20", "segment": "Enterprise", "closed_at": "2026-01-02"},
    {"order_id": "C-3", "amount": "100", "segment": "SMB", "closed_at": "2026-01-03"},
    {"order_id": "D-4", "amount": "-5", "segment": "SMB", "closed_at": "not-a-date"},
    {"order_id": "E-5", "amount": "", "segment": "", "closed_at": "2026-01-05"},
]


def phase3_sales_parquet_bytes() -> bytes:
    """Return the immutable Parquet artifact for the hand-checked fixture."""

    table = pa.table(
        {
            "order_id": [row["order_id"] for row in PHASE3_EXPECTED_PREVIEW_ROWS],
            "amount": [row["amount"] for row in PHASE3_EXPECTED_PREVIEW_ROWS],
            "segment": [row["segment"] for row in PHASE3_EXPECTED_PREVIEW_ROWS],
            "closed_at": [row["closed_at"] for row in PHASE3_EXPECTED_PREVIEW_ROWS],
        }
    )
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    return output.getvalue()


def empty_preview_parquet_bytes() -> bytes:
    """Return an empty artifact with the same stable preview columns."""

    table = pa.table(
        {
            "order_id": pa.array([], type=pa.string()),
            "amount": pa.array([], type=pa.string()),
            "segment": pa.array([], type=pa.string()),
            "closed_at": pa.array([], type=pa.string()),
        }
    )
    output = BytesIO()
    pq.write_table(table, output, compression="snappy", use_dictionary=False)
    return output.getvalue()
