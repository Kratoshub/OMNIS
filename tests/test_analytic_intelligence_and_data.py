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
