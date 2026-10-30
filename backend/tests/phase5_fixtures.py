"""Hand-calculated Phase 5 analytics fixtures.

Every expected value in this module is derived from the CSV rows by hand and is
recomputed independently in ``test_analytics_fixtures.py`` with plain ``Decimal``
arithmetic. The fixtures are inputs for the KPI service tests; they never depend on
the service implementation.

Sales fixture notes (12 rows):

- ``O-1001`` appears twice with identical values: duplicate rows are preserved.
- ``O-1004`` is a return: negative revenue and negative quantity.
- ``O-1005`` is a zero-revenue order with quantity zero.
- ``O-1006`` has an empty revenue value and is excluded from revenue only.
- ``O-1007`` has an empty quantity and is excluded from units sold only.
- ``O-1011`` has an unparseable revenue value and is excluded from revenue only.
- Hardware revenue: 120 + 120 + 80.50 + 200 - 30 + 150 + 60 = 700.50
- Software revenue: 0 + 90 + 75 = 165.00
- Total revenue: 865.50; units: 17; distinct orders: 11; AOV: 865.50 / 11 = 78.68
"""

from __future__ import annotations

from decimal import Decimal

PHASE5_SALES_CSV = (
    b"order_id,order_date,revenue,quantity,unit_price,product,category,region\n"
    b"O-1001,2026-01-05,120.00,2,60.00,Widget,Hardware,North\n"
    b"O-1001,2026-01-05,120.00,2,60.00,Widget,Hardware,North\n"
    b"O-1002,2026-01-12,80.50,1,80.50,Gadget,Hardware,South\n"
    b"O-1003,2026-02-03,200.00,4,50.00,Widget,Hardware,North\n"
    b"O-1004,2026-02-10,-30.00,-1,30.00,Gadget,Hardware,South\n"
    b"O-1005,2026-03-02,0.00,0,0.00,Service,Software,East\n"
    b"O-1006,2026-03-15,,2,45.00,Support,Software,East\n"
    b"O-1007,2026-04-01,150.00,,,Widget,Hardware,West\n"
    b"O-1008,2026-04-20,90.00,3,30.00,Gadget,Software,West\n"
    b"O-1009,2026-05-05,75.00,1,75.00,NewThing,Software,North\n"
    b"O-1010,2026-05-18,60.00,2,30.00,Widget,Hardware,North\n"
    b"O-1011,2026-05-25,not-a-number,1,60.00,Widget,Hardware,North\n"
)

PHASE5_MAPPING = {
    "date": "order_date",
    "revenue": "revenue",
    "quantity": "quantity",
    "unit_price": "unit_price",
    "order_id": "order_id",
    "product": "product",
    "category": "category",
    "region": "region",
}

PHASE5_EXPECTED = {
    "row_count": 12,
    "revenue": Decimal("865.50"),
    "units_sold": Decimal("17.00"),
    "order_count": 11,
    "average_order_value": Decimal("78.68"),
    "negative_revenue_rows": 1,
    "negative_quantity_rows": 1,
    "zero_revenue_rows": 1,
    "missing_revenue_values": 1,
    "unparseable_revenue_values": 1,
    "missing_quantity_values": 1,
    "missing_order_id_values": 0,
    "first_date": "2026-01-05",
    "anchor_date": "2026-05-25",
}

PHASE5_EXPECTED_MONTHLY_REVENUE = {
    "2026-01": Decimal("320.50"),
    "2026-02": Decimal("170.00"),
    "2026-03": Decimal("0.00"),
    "2026-04": Decimal("240.00"),
    "2026-05": Decimal("135.00"),
}

PHASE5_EXPECTED_CATEGORY_REVENUE = {
    "Hardware": Decimal("700.50"),
    "Software": Decimal("165.00"),
}

# 2026-01-01..2026-03-31 (A) versus 2026-04-01..2026-05-31 (B).
PHASE5_EXPECTED_COMPARISON = {
    "period_a_revenue": Decimal("490.50"),
    "period_b_revenue": Decimal("375.00"),
    "delta": Decimal("-115.50"),
    "change_percent": Decimal("-23.55"),
    "groups": {
        "Hardware": {
            "period_a": Decimal("490.50"),
            "period_b": Decimal("210.00"),
            "delta": Decimal("-280.50"),
            "contribution_percent": Decimal("242.86"),
            "status": "existing",
        },
        "Software": {
            "period_a": Decimal("0.00"),
            "period_b": Decimal("165.00"),
            "delta": Decimal("165.00"),
            "contribution_percent": Decimal("-142.86"),
            "status": "new",
        },
    },
}

# Alpha/Beta exist in January; Alpha/Gamma exist in February. Total delta is 30,
# so contribution is available while Beta vanishes and Gamma is new.
PHASE5_GROUP_SHIFT_CSV = (
    b"order_id,order_date,revenue,quantity,unit_price,product,category,region\n"
    b"G-1,2026-01-10,100.00,1,100.00,Alpha,Alpha,North\n"
    b"G-2,2026-01-11,50.00,1,50.00,Beta,Beta,North\n"
    b"G-3,2026-02-10,120.00,1,120.00,Alpha,Alpha,North\n"
    b"G-4,2026-02-11,60.00,1,60.00,Gamma,Gamma,North\n"
)

PHASE5_GROUP_SHIFT_MAPPING = {
    "date": "order_date",
    "revenue": "revenue",
    "quantity": "quantity",
    "unit_price": "unit_price",
    "order_id": "order_id",
    "product": "product",
    "category": "category",
    "region": "region",
}

PHASE5_EXPECTED_GROUP_SHIFT = {
    "period_a_revenue": Decimal("150.00"),
    "period_b_revenue": Decimal("180.00"),
    "delta": Decimal("30.00"),
    "change_percent": Decimal("20.00"),
    "groups": {
        "Alpha": {
            "delta": Decimal("20.00"),
            "contribution_percent": Decimal("66.67"),
            "status": "existing",
        },
        "Beta": {
            "delta": Decimal("-50.00"),
            "contribution_percent": Decimal("-166.67"),
            "status": "vanished",
        },
        "Gamma": {
            "delta": Decimal("60.00"),
            "contribution_percent": Decimal("200.00"),
            "status": "new",
        },
    },
}

PHASE5_MIXED_CURRENCY_CSV = (
    b"order_id,order_date,revenue,quantity,unit_price,product,category,region\n"
    b"M-1,2026-01-01,$10.00,1,$10.00,A,Alpha,North\n"
    b"M-2,2026-01-02,\xe2\x82\xac20.00,2,\xe2\x82\xac10.00,B,Beta,South\n"
)

PHASE5_SINGLE_CURRENCY_CSV = (
    b"order_id,order_date,revenue,quantity,unit_price,product,category,region\n"
    b"S-1,2026-01-01,$10.00,1,$10.00,A,Alpha,North\n"
    b"S-2,2026-01-02,$20.00,2,$10.00,B,Beta,South\n"
)

PHASE5_MISSING_FIELDS_CSV = b"order_id,order_date,quantity\nN-1,2026-01-01,1\nN-2,2026-01-02,2\n"

PHASE5_LEAP_DAY_CSV = (
    b"order_id,order_date,revenue,quantity,unit_price,product,category,region\n"
    b"L-1,2024-02-29,10.00,1,10.00,A,Alpha,North\n"
    b"L-2,2024-03-01,20.00,2,10.00,B,Beta,South\n"
)

PHASE5_ALL_NEGATIVE_CSV = (
    b"order_id,order_date,revenue,quantity,unit_price,product,category,region\n"
    b"A-1,2026-01-01,-50.00,-2,25.00,A,Alpha,North\n"
    b"A-2,2026-01-02,-25.00,-1,25.00,B,Beta,South\n"
)

PHASE5_EXPECTED_ALL_NEGATIVE = {
    "net_revenue": Decimal("-75.00"),
    "net_units": Decimal("-3.00"),
    "order_count": 2,
    "average_order_value": Decimal("-37.50"),
    "excluded_revenue": Decimal("0.00"),
    "excluded_units": Decimal("0.00"),
    "excluded_order_count": 0,
    "excluded_rows": 2,
}
