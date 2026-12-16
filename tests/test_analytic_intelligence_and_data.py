"""E2E tests for OMNIS V2 CP-5: OMNIS Analytic Intelligence, 7-Day Branded PDF Export & Data Analysis."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.analytics.analytic_intelligence import (
    AnalyticIntelligenceService,
    profile_and_query_dataset,
)


def test_data_analysis_profiles_csv_detects_anomalies_and_executes_verified_sql() -> None:
    csv_data = (
        "region,revenue,orders\n"
        "North,100,5\n"
        "North,105,6\n"
        "North,102,5\n"
        "South,98,4\n"
        "South,101,5\n"
        "South,99,4\n"
        "West,103,5\n"
        "West,97,4\n"
        "West,100,5\n"
        "East,9500,100\n"
    ).encode("utf-8")

    res = profile_and_query_dataset(
        filename="sales.csv",
        raw_bytes=csv_data,
        question="average revenue by region",
    )
    assert res["row_count"] == 10
    assert res["column_count"] == 3
    rev_col = next(c for c in res["columns"] if c["name"] == "revenue")
    assert rev_col["dtype"] == "numeric"
    assert rev_col["max"] == 9500.0
    assert any(a["column"] == "revenue" and a["type"] == "numeric_outlier" for a in res["anomalies"])
    assert res["query_result"] is not None
    assert res["query_result"]["row_count"] >= 1

    # Destructive SQL must be strictly blocked by read-only firewall
    with pytest.raises(PermissionError, match="read-only SELECT"):
        profile_and_query_dataset(filename="sales.csv", raw_bytes=csv_data, sql_query="DROP TABLE dataset")


def test_analytic_intelligence_7_day_gate_and_branded_pdf_export(tmp_path: Path) -> None:
    meta_path = tmp_path / "install_meta.json"
    svc = AnalyticIntelligenceService(meta_path)

    # Day 0 install -> PDF export MUST be gated
    snap = svc.get_snapshot("siva")
    assert snap["install"]["pdf_export_unlocked"] is False
    assert snap["install"]["days_remaining_for_pdf"] == 7
    with pytest.raises(PermissionError, match="unlocks after 7 days"):
        svc.export_branded_pdf("siva", owner_name="Siva")

    # Simulate an install from 9 days ago -> PDF export unlocks and produces valid %PDF binary!
    nine_days_ago = (datetime.now(UTC) - timedelta(days=9)).isoformat(timespec="seconds")
    meta_path.write_text(json.dumps({"installed_at": nine_days_ago, "version": "2.0.0"}), encoding="utf-8")
    svc2 = AnalyticIntelligenceService(meta_path)
    snap2 = svc2.get_snapshot("siva")
    assert snap2["install"]["pdf_export_unlocked"] is True
    assert snap2["install"]["days_active"] >= 9

    pdf_bytes = svc2.export_branded_pdf("siva", owner_name="Siva")
    assert pdf_bytes[:5] == b"%PDF-"
    assert len(pdf_bytes) > 5000


def test_data_analysis_sales_csv_nl_queries_id_date_classification_and_smart_charts() -> None:
    sample_csv = (
        "Product_ID,Sale_Date,Sales_Rep,Region,Sales_Amount,Quantity_Sold,Product_Category,"
        "Unit_Cost,Unit_Price,Customer_Type,Discount,Payment_Method,Sales_Channel,Region_and_Sales_Rep\n"
        "1052,2023-02-03,Bob,North,5053.97,18,Furniture,152.75,267.22,Returning,0.09,Cash,Online,North-Bob\n"
        "1093,2023-04-21,Bob,West,4384.02,17,Furniture,3816.39,4209.44,Returning,0.11,Cash,Retail,West-Bob\n"
        "1015,2023-09-21,David,South,4631.23,30,Food,261.56,371.4,Returning,0.2,Bank Transfer,Retail,South-David\n"
        "1072,2023-08-24,Bob,South,2167.94,39,Clothing,4330.03,4467.75,New,0.02,Credit Card,Retail,South-Bob\n"
        "1061,2023-03-24,Charlie,East,3750.2,13,Electronics,637.37,692.71,New,0.08,Credit Card,Online,East-Charlie\n"
        "1087,2023-01-06,Eve,South,7698.92,46,Furniture,3702.51,3964.65,New,0.12,Bank Transfer,Online,South-Eve\n"
    ).encode("utf-8")

    # 1. Plain-English "how many sales are recorded" returns verified aggregate count + sales totals (never SELECT * LIMIT 10)
    r1 = profile_and_query_dataset(filename="sales_data.csv", raw_bytes=sample_csv, question="how many sales are recorded")
    col_types = {c["name"]: c["dtype"] for c in r1["columns"]}
    assert col_types["Product_ID"] == "identifier"
    assert col_types["Sale_Date"] == "date"
    assert col_types["Sales_Amount"] == "numeric"
    assert "Sale_Date" not in r1["chart_title"]
    assert len(r1["chart_dimensions"]) >= 3
    assert r1["query_result"] is not None
    assert r1["query_result"]["rows"][0]["total_records"] == 6
    assert round(float(r1["query_result"]["rows"][0]["total_Sales_Amount"]), 2) == 27686.28
    assert "6" in r1["answer_summary"]

    # 2. Column-aware grouping ("total sales by region") uses Sales_Amount (never Product_ID) grouped by Region
    r2 = profile_and_query_dataset(filename="sales_data.csv", raw_bytes=sample_csv, question="total sales by region")
    assert r2["query_result"] is not None
    assert 'GROUP BY "Region"' in r2["query_result"]["sql"]
    assert '"Sales_Amount"' in r2["query_result"]["sql"]
    assert r2["query_result"]["rows"][0]["Region"] == "South"

    # 3. Value-aware filtering ("how many sales in South") applies WHERE "Region" = 'South'
    r3 = profile_and_query_dataset(filename="sales_data.csv", raw_bytes=sample_csv, question="how many sales in South")
    assert r3["query_result"] is not None
    assert r3["query_result"]["rows"][0]["total_records"] == 3

    # 4. Branded OMNIS Data Analysis PDF export produces valid %PDF binary immediately
    from app.analytics.analytic_intelligence import export_data_analysis_pdf

    pdf_bytes = export_data_analysis_pdf(r2, owner_name="Siva", question="total sales by region")
    assert pdf_bytes[:5] == b"%PDF-"
    assert len(pdf_bytes) > 5000


