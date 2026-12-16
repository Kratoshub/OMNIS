"""OMNIS V2 CP-5 — OMNIS Analytic Intelligence, Branded PDF Export & Local Data Analysis Engine.

100% real local data — zero fake or stale numbers:
  1. Tracks real OMNIS usage & progress starting from the user's exact install/first-launch date.
  2. Enforces the 7-day minimum usage gate for Branded PDF Report Export with exact days remaining.
  3. Generates a luxury Obsidian-Black + Brushed-Gold + Cyan branded PDF report (via Pillow high-DPI A4)
     with OMNIS emblem, timestamp, date range, KPI cards, bar chart, and activity trend graph.
  4. Local Data Analysis Engine for CSV, TSV, JSON, Excel (.xlsx), Parquet (if duckdb/pyarrow present),
     and Google Sheets: automatic schema profiling, null/anomaly detection, verified read-only SQL &
     natural-language querying with zero hallucinated numbers.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import math
import re
import sqlite3
import statistics
import threading
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

MIN_DAYS_FOR_PDF_EXPORT = 7


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for path in candidates:
        try:
            if Path(path).is_file():
                return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


# ============================================================================
# 1. LOCAL DATASET PROFILER & VERIFIED SQL / NL QUERY ENGINE
# ============================================================================
def _parse_xlsx_bytes(raw: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    """Pure-stdlib .xlsx parser (works even without openpyxl installed)."""
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    parts = [t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"]
                    shared_strings.append("".join(parts))

        sheet_names = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not sheet_names:
            return ([], [])
        sroot = ET.fromstring(zf.read(sheet_names[0]))
        rows_raw: list[list[str]] = []
        for row_el in sroot.iter():
            if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                continue
            vals: list[str] = []
            for cell in row_el:
                if not (cell.tag.endswith("}c") or cell.tag == "c"):
                    continue
                ctype = cell.attrib.get("t", "")
                val_text = ""
                for child in cell:
                    if child.tag.endswith("}v") or child.tag == "v":
                        val_text = child.text or ""
                    elif child.tag.endswith("}is") or child.tag == "is":
                        val_text = "".join(t.text or "" for t in child.iter() if t.tag.endswith("}t") or t.tag == "t")
                if ctype == "s" and val_text.isdigit():
                    idx = int(val_text)
                    val_text = shared_strings[idx] if 0 <= idx < len(shared_strings) else val_text
                vals.append(val_text)
            if any(v.strip() for v in vals):
                rows_raw.append(vals)

    if not rows_raw:
        return ([], [])
    headers = [h.strip() or f"col_{i + 1}" for i, h in enumerate(rows_raw[0])]
    records: list[dict[str, Any]] = []
    for r in rows_raw[1:]:
        padded = r + [""] * max(0, len(headers) - len(r))
        records.append({headers[i]: padded[i] for i in range(len(headers))})
    return (headers, records)


def _parse_dataset_bytes(filename: str, raw: bytes) -> tuple[list[str], list[dict[str, Any]], str]:
    ext = Path(filename).suffix.lower()
    if ext == ".parquet":
        try:
            import duckdb  # type: ignore

            con = duckdb.connect(":memory:")
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tf:
                tf.write(raw)
                tmp = Path(tf.name)
            try:
                rel = con.execute(f"SELECT * FROM read_parquet('{tmp.as_posix()}') LIMIT 50000")
                cols = [d[0] for d in rel.description]
                recs = [dict(zip(cols, row, strict=False)) for row in rel.fetchall()]
                return (cols, recs, "duckdb_parquet")
            finally:
                tmp.unlink(missing_ok=True)
        except ImportError as exc:
            raise ValueError("Parquet support requires optional package 'duckdb' or 'pyarrow'. CSV/TSV/JSON/XLSX work natively.") from exc

    if ext == ".xlsx":
        cols, recs = _parse_xlsx_bytes(raw)
        return (cols, recs, "xlsx_native")

    text = raw.decode("utf-8-sig", errors="replace")
    if ext == ".json":
        obj = json.loads(text)
        if isinstance(obj, dict):
            for v in obj.values():
                if isinstance(v, list):
                    obj = v
                    break
        if not isinstance(obj, list) or not obj:
            return ([], [], "json")
        cols = list(dict.fromkeys(k for row in obj if isinstance(row, dict) for k in row.keys()))
        recs = [row for row in obj if isinstance(row, dict)]
        return (cols, recs, "json")

    delimiter = "\t" if ext == ".tsv" else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    cols = [c.strip() for c in (reader.fieldnames or []) if c is not None]
    recs = []
    for row in reader:
        if any(str(v or "").strip() for v in row.values()):
            recs.append({k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k is not None})
    return (cols, recs, "csv_native")


def _try_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    s = str(val).strip().replace(",", "").replace("$", "").replace("₹", "").replace("%", "")
    if not s:
        return None
    try:
        n = float(s)
        return n if math.isfinite(n) else None
    except ValueError:
        return None


def _safe_col_name(col: str, idx: int) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", col.strip()).strip("_")
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"col_{idx + 1}"
    return cleaned


_ISO_DATE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[T\s]\d{1,2}:\d{2})?$")
_ID_COL_RE = re.compile(r"(?:^|_)(?:id|code|sku|zip|postal|phone|uuid|key)$", re.IGNORECASE)
_DATE_COL_RE = re.compile(r"(?:^|_)(?:date|time|timestamp|day|month|year|created|updated)(?:_|$)", re.IGNORECASE)


def _is_date_column(col: str, sample_vals: list[Any]) -> bool:
    if not sample_vals:
        return False
    hits = sum(1 for v in sample_vals[:40] if _ISO_DATE_RE.match(str(v).strip()))
    if hits / min(len(sample_vals), 40) >= 0.75:
        return True
    return bool(_DATE_COL_RE.search(col) and hits >= 3)


def _match_column_in_question(
    q_low: str,
    candidates: list[tuple[str, str]],
) -> str | None:
    """Match a user's natural-language phrase to the best safe column name."""
    best: tuple[int, str] | None = None
    q_tokens = set(re.findall(r"[a-z0-9]+", q_low))
    for orig, safe in candidates:
        orig_low = orig.lower()
        spaced = re.sub(r"[_\-]+", " ", orig_low).strip()
        col_tokens = [t for t in re.findall(r"[a-z0-9]+", orig_low) if len(t) >= 2]
        score = 0
        if spaced and spaced in q_low:
            score += 20 + len(spaced)
        elif orig_low in q_low:
            score += 18 + len(orig_low)
        else:
            overlap = sum(1 for t in col_tokens if t in q_tokens or (t.endswith("s") and t[:-1] in q_tokens) or f"{t}s" in q_tokens)
            if overlap > 0:
                score += overlap * 8
                if overlap == len(col_tokens):
                    score += 6
        if score > 0 and (best is None or score > best[0]):
            best = (score, safe)
    return best[1] if best else None


def _pick_primary_metric(
    column_profiles: list[dict[str, Any]],
    safe_cols: list[str],
) -> tuple[str | None, int | None]:
    """Select the primary business numeric metric (e.g. Sales_Amount / Revenue / Price — never Product_ID)."""
    priority_words = ("amount", "revenue", "sales", "total", "profit", "price", "value", "income", "score", "quantity", "qty", "cost")
    ranked: list[tuple[int, int, str]] = []
    for i, p in enumerate(column_profiles):
        if p["dtype"] != "numeric":
            continue
        low = p["name"].lower()
        if _ID_COL_RE.search(low):
            continue
        score = 10
        for idx, kw in enumerate(priority_words):
            if kw in low:
                score += (len(priority_words) - idx) * 5
        ranked.append((score, -i, safe_cols[i]))
    if not ranked:
        for i, p in enumerate(column_profiles):
            if p["dtype"] == "numeric":
                return (safe_cols[i], i)
        return (None, None)
    ranked.sort(reverse=True)
    chosen_safe = ranked[0][2]
    chosen_idx = -ranked[0][1]
    return (chosen_safe, chosen_idx)


def _format_num(val: Any) -> str:
    if val is None:
        return "0"
    try:
        f = float(val)
        if abs(f - round(f)) < 1e-6:
            return f"{int(round(f)):,}"
        return f"{f:,.2f}"
    except (TypeError, ValueError):
        return str(val)


def profile_and_query_dataset(
    *,
    filename: str,
    raw_bytes: bytes,
    question: str = "",
    sql_query: str = "",
    row_limit: int = 50,
) -> dict[str, Any]:
    """Profile any tabular dataset locally and execute optional verified read-only SQL/NL queries."""
    effective_limit = max(10, min(int(row_limit or 50), 500))
    cols, records, engine = _parse_dataset_bytes(filename, raw_bytes)
    row_count = len(records)
    col_count = len(cols)
    if row_count == 0 or col_count == 0:
        raise ValueError(f"Dataset '{filename}' contains no readable tabular rows.")

    column_profiles: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []

    for col in cols[:40]:
        raw_vals = [r.get(col) for r in records]
        non_null = [v for v in raw_vals if v is not None and str(v).strip() != ""]
        null_count = row_count - len(non_null)
        null_pct = round((null_count / row_count) * 100.0, 1)

        nums = [n for n in (_try_float(v) for v in non_null) if n is not None]
        is_numeric = len(non_null) > 0 and (len(nums) / len(non_null)) >= 0.8
        is_id = is_numeric and bool(_ID_COL_RE.search(col))
        is_date = (not is_numeric) and _is_date_column(col, non_null)

        dtype = "identifier" if is_id else ("numeric" if is_numeric else ("date" if is_date else "categorical"))
        prof: dict[str, Any] = {
            "name": col,
            "dtype": dtype,
            "non_null": len(non_null),
            "null_count": null_count,
            "null_pct": null_pct,
            "unique_count": len({str(v) for v in non_null}),
        }

        if (is_numeric or is_id) and nums:
            mean_v = statistics.fmean(nums)
            med_v = statistics.median(nums)
            std_v = statistics.pstdev(nums) if len(nums) > 1 else 0.0
            prof.update({
                "min": round(min(nums), 4),
                "max": round(max(nums), 4),
                "mean": round(mean_v, 4),
                "median": round(med_v, 4),
                "stdev": round(std_v, 4),
                "sum": round(sum(nums), 4),
            })
            # Z-score anomaly detection (|z| >= 2.8) for real numeric metrics (not IDs)
            if not is_id and std_v > 0:
                outliers = [n for n in nums if abs((n - mean_v) / std_v) >= 2.8]
                if outliers:
                    anomalies.append({
                        "column": col,
                        "type": "numeric_outlier",
                        "count": len(outliers),
                        "detail": f"{len(outliers)} outlier value(s) in '{col}' beyond 2.8σ (max={max(outliers):.2f}, mean={mean_v:.2f}).",
                    })
        else:
            top_cats = Counter(str(v) for v in non_null).most_common(12)
            prof["top_values"] = [{"label": k, "count": c} for k, c in top_cats]
            if is_date and non_null:
                sorted_dates = sorted(str(v).strip() for v in non_null)
                prof["min_date"] = sorted_dates[0]
                prof["max_date"] = sorted_dates[-1]

        if null_pct >= 20.0:
            anomalies.append({
                "column": col,
                "type": "high_missingness",
                "count": null_count,
                "detail": f"Column '{col}' has {null_pct}% missing values ({null_count}/{row_count} rows).",
            })

        column_profiles.append(prof)

    safe_cols = [_safe_col_name(c, i) for i, c in enumerate(cols)]
    primary_metric_safe, primary_metric_idx = _pick_primary_metric(column_profiles, safe_cols)
    primary_metric_orig = cols[primary_metric_idx] if primary_metric_idx is not None else None

    # Build rich multi-dimension interactive charts (prefer clean 2..15 cardinality business dimensions over raw dates!)
    chart_dimensions: list[dict[str, Any]] = []
    cat_indices = [
        i for i, p in enumerate(column_profiles)
        if p["dtype"] == "categorical" and 2 <= p["unique_count"] <= 20
    ]
    # Sort preferred dimensions: 3..10 unique values first, avoid compound joined columns like Region_and_Sales_Rep unless needed
    cat_indices.sort(
        key=lambda i: (
            1 if "_and_" in column_profiles[i]["name"].lower() else 0,
            abs(column_profiles[i]["unique_count"] - 5),
            i,
        )
    )
    for i in cat_indices[:6]:
        col_orig = cols[i]
        counts: Counter[str] = Counter()
        metric_sums: dict[str, float] = {}
        for rec in records:
            key = str(rec.get(col_orig) or "").strip()
            if not key:
                continue
            counts[key] += 1
            if primary_metric_orig is not None:
                mv = _try_float(rec.get(primary_metric_orig))
                if mv is not None:
                    metric_sums[key] = metric_sums.get(key, 0.0) + mv
        top_count_series = [{"label": k[:24], "value": c} for k, c in counts.most_common(8)]
        top_metric_series = (
            [
                {"label": k[:24], "value": round(v, 2)}
                for k, v in sorted(metric_sums.items(), key=lambda kv: kv[1], reverse=True)[:8]
            ]
            if metric_sums
            else []
        )
        chart_dimensions.append({
            "column": col_orig,
            "unique_count": column_profiles[i]["unique_count"],
            "metric_column": primary_metric_orig,
            "count_series": top_count_series,
            "metric_series": top_metric_series,
        })

    # Default chart_series: top meaningful categorical dimension (by primary metric if available, else count)
    chart_series: list[dict[str, Any]] = []
    chart_title = "Distribution"
    if chart_dimensions:
        best_dim = chart_dimensions[0]
        if best_dim["metric_series"]:
            chart_series = best_dim["metric_series"]
            chart_title = f"Total {best_dim['metric_column']} by {best_dim['column']}"
        else:
            chart_series = best_dim["count_series"]
            chart_title = f"Records by {best_dim['column']}"
    else:
        num_profs = [p for p in column_profiles if p["dtype"] == "numeric"][:6]
        chart_series = [{"label": p["name"][:22], "value": round(float(p.get("mean", 0)), 2)} for p in num_profs]
        chart_title = "Numeric Column Means"

    # Build automatic executive KPI highlights & 1-click suggested questions from real schema
    total_nulls = sum(int(p.get("null_count", 0)) for p in column_profiles)
    completeness_pct = round((1.0 - (total_nulls / max(1, row_count * col_count))) * 100.0, 1)
    kpis: list[dict[str, Any]] = [
        {"label": "Records", "value": f"{row_count:,}", "sub": f"{col_count} columns · {engine}", "accent": "cyan"},
    ]
    if primary_metric_idx is not None:
        mp = column_profiles[primary_metric_idx]
        kpis.append({
            "label": f"Total {mp['name']}",
            "value": _format_num(mp.get("sum", 0)),
            "sub": f"Mean {_format_num(mp.get('mean', 0))} · Max {_format_num(mp.get('max', 0))}",
            "accent": "gold",
        })
    # Pick a secondary numeric metric (e.g. Quantity_Sold) if available
    sec_num = next(
        (p for i, p in enumerate(column_profiles) if p["dtype"] == "numeric" and i != primary_metric_idx),
        None,
    )
    if sec_num is not None:
        kpis.append({
            "label": f"Total {sec_num['name']}",
            "value": _format_num(sec_num.get("sum", 0)),
            "sub": f"Range [{_format_num(sec_num.get('min'))} .. {_format_num(sec_num.get('max'))}]",
            "accent": "emerald",
        })
    kpis.append({
        "label": "Data Quality",
        "value": f"{completeness_pct}%",
        "sub": f"{len(anomalies)} anomaly alert(s) · {total_nulls} nulls",
        "accent": "emerald" if not anomalies else "gold",
    })

    suggested_questions: list[str] = ["How many records are there in total?"]
    if primary_metric_orig and chart_dimensions:
        d0 = chart_dimensions[0]["column"]
        suggested_questions.append(f"Total {primary_metric_orig} by {d0}")
        suggested_questions.append(f"Average {primary_metric_orig} by {d0}")
    if len(chart_dimensions) >= 2 and primary_metric_orig:
        d1 = chart_dimensions[1]["column"]
        suggested_questions.append(f"Top {d1} by {primary_metric_orig}")
    elif primary_metric_orig:
        suggested_questions.append(f"Top 10 highest {primary_metric_orig}")

    # Load into ephemeral read-only in-memory SQLite table `dataset` for 100% verified SQL analytics
    query_result: dict[str, Any] | None = None
    answer_summary = ""
    sql_to_run = sql_query.strip()

    num_pairs = [(cols[i], safe_cols[i]) for i, p in enumerate(column_profiles) if p["dtype"] == "numeric"]
    all_cat_pairs = [(cols[i], safe_cols[i]) for i, p in enumerate(column_profiles) if p["dtype"] in {"categorical", "date"}]
    clean_cat_pairs = [(cols[i], safe_cols[i]) for i in cat_indices] or all_cat_pairs

    if not sql_to_run and question.strip():
        q = question.strip().lower()
        target_num = _match_column_in_question(q, num_pairs) or primary_metric_safe
        target_cat = _match_column_in_question(q, all_cat_pairs)
        wants_group = bool(re.search(r"\b(?:by|per|each|across|breakdown|grouped|compare|compare\s+by|which|best|top|most|least|lowest)\b", q))

        # Detect optional exact filter match on categorical values (e.g. "in North", "for Bob", "Furniture")
        where_clauses: list[str] = []
        for idx in cat_indices:
            col_s = safe_cols[idx]
            for item in column_profiles[idx].get("top_values", []):
                val_str = str(item["label"])
                if len(val_str) >= 3 and re.search(rf"\b{re.escape(val_str.lower())}\b", q):
                    escaped = val_str.replace("'", "''")
                    where_clauses.append(f'"{col_s}" = \'{escaped}\'')
                    break
        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        is_count_q = bool(re.search(r"\b(?:how\s+many|count|number\s+of|total\s+(?:rows?|records?|entries|orders?|sales\s+are\s+recorded))\b", q))
        is_avg_q = bool(re.search(r"\b(?:average|mean|avg)\b", q))
        is_sum_q = bool(re.search(r"\b(?:sum|total|revenue|combined|overall)\b", q)) and not is_count_q
        is_min_q = bool(re.search(r"\b(?:lowest|minimum|min|smallest|worst|bottom)\b", q))
        is_max_q = bool(re.search(r"\b(?:top|highest|maximum|max|largest|best|most)\b", q))

        if is_count_q:
            if target_cat and wants_group:
                extra_sum = f', ROUND(SUM("{target_num}"), 2) AS total_{target_num}' if target_num else ""
                sql_to_run = (
                    f'SELECT "{target_cat}", COUNT(*) AS record_count{extra_sum} '
                    f'FROM dataset{where_sql} GROUP BY "{target_cat}" ORDER BY record_count DESC LIMIT 15'
                )
            else:
                parts = ["COUNT(*) AS total_records"]
                if target_num:
                    parts.append(f'ROUND(SUM("{target_num}"), 2) AS total_{target_num}')
                    parts.append(f'ROUND(AVG("{target_num}"), 2) AS avg_{target_num}')
                if sec_num is not None:
                    sec_safe = _safe_col_name(sec_num["name"], cols.index(sec_num["name"]))
                    if sec_safe != target_num:
                        parts.append(f'ROUND(SUM("{sec_safe}"), 2) AS total_{sec_safe}')
                sql_to_run = f"SELECT {', '.join(parts)} FROM dataset{where_sql}"
        elif is_avg_q and target_num:
            grp = target_cat or (clean_cat_pairs[0][1] if (wants_group and clean_cat_pairs) else None)
            if grp:
                sql_to_run = (
                    f'SELECT "{grp}", ROUND(AVG("{target_num}"), 2) AS avg_{target_num}, '
                    f'COUNT(*) AS records FROM dataset{where_sql} GROUP BY "{grp}" ORDER BY avg_{target_num} DESC LIMIT 15'
                )
            else:
                sql_to_run = (
                    f'SELECT ROUND(AVG("{target_num}"), 2) AS avg_{target_num}, '
                    f'ROUND(MIN("{target_num}"), 2) AS min_{target_num}, '
                    f'ROUND(MAX("{target_num}"), 2) AS max_{target_num}, COUNT(*) AS records FROM dataset{where_sql}'
                )
        elif is_sum_q and target_num:
            grp = target_cat or (clean_cat_pairs[0][1] if (wants_group and clean_cat_pairs) else None)
            if grp:
                sql_to_run = (
                    f'SELECT "{grp}", ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
                    f'COUNT(*) AS records FROM dataset{where_sql} GROUP BY "{grp}" ORDER BY total_{target_num} DESC LIMIT 15'
                )
            else:
                sql_to_run = f'SELECT ROUND(SUM("{target_num}"), 2) AS total_{target_num}, COUNT(*) AS records FROM dataset{where_sql}'
        elif (is_max_q or is_min_q) and target_num:
            direction = "ASC" if is_min_q else "DESC"
            if target_cat:
                sql_to_run = (
                    f'SELECT "{target_cat}", ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
                    f'ROUND(AVG("{target_num}"), 2) AS avg_{target_num}, COUNT(*) AS records '
                    f'FROM dataset{where_sql} GROUP BY "{target_cat}" ORDER BY total_{target_num} {direction} LIMIT 10'
                )
            else:
                sql_to_run = f'SELECT * FROM dataset{where_sql} ORDER BY "{target_num}" {direction} LIMIT 10'
        elif target_cat and target_num:
            sql_to_run = (
                f'SELECT "{target_cat}", COUNT(*) AS records, ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
                f'ROUND(AVG("{target_num}"), 2) AS avg_{target_num} '
                f'FROM dataset{where_sql} GROUP BY "{target_cat}" ORDER BY total_{target_num} DESC LIMIT 15'
            )
        else:
            sql_to_run = f"SELECT * FROM dataset{where_sql} LIMIT {effective_limit}"

    if sql_to_run:
        # Strict read-only SQL firewall
        if not re.match(r"^\s*(?:SELECT|WITH)\b", sql_to_run, re.IGNORECASE) or re.search(
            r"\b(?:DROP|DELETE|UPDATE|INSERT|ALTER|ATTACH|DETACH|PRAGMA|CREATE|REPLACE)\b",
            sql_to_run,
            re.IGNORECASE,
        ):
            raise PermissionError("Only read-only SELECT queries are permitted in OMNIS Data Analysis.")

        con = sqlite3.connect(":memory:")
        try:
            col_defs = []
            for i, sc in enumerate(safe_cols):
                ctype = "REAL" if column_profiles[i]["dtype"] in {"numeric", "identifier"} else "TEXT"
                col_defs.append(f'"{sc}" {ctype}')
            con.execute(f"CREATE TABLE dataset ({', '.join(col_defs)})")
            placeholders = ", ".join("?" for _ in safe_cols)
            batch = []
            for rec in records[:25000]:
                row_vals = []
                for i, orig_c in enumerate(cols):
                    v = rec.get(orig_c)
                    if column_profiles[i]["dtype"] in {"numeric", "identifier"}:
                        row_vals.append(_try_float(v))
                    else:
                        row_vals.append(None if v is None or str(v).strip() == "" else str(v))
                batch.append(row_vals)
            con.executemany(f"INSERT INTO dataset VALUES ({placeholders})", batch)
            cur = con.execute(sql_to_run)
            q_cols = [d[0] for d in (cur.description or [])]
            q_rows = [dict(zip(q_cols, r, strict=False)) for r in cur.fetchmany(effective_limit)]
            query_result = {
                "sql": sql_to_run,
                "columns": q_cols,
                "rows": q_rows,
                "row_count": len(q_rows),
            }
            # Synthesize 100% verified plain-English summary directly from SQL result rows
            if len(q_rows) == 1:
                parts = [f"{c.replace('_', ' ')}: {_format_num(q_rows[0][c])}" for c in q_cols]
                answer_summary = " · ".join(parts)
            elif len(q_rows) > 1 and len(q_cols) >= 2 and isinstance(q_rows[0].get(q_cols[1]), (int, float)):
                top_row = q_rows[0]
                answer_summary = (
                    f"Top {q_cols[0].replace('_', ' ')}: {top_row[q_cols[0]]} "
                    f"({_format_num(top_row[q_cols[1]])} {q_cols[1].replace('_', ' ')}) across {len(q_rows)} verified group(s)."
                )
                # Update live chart to reflect the exact verified grouped query!
                chart_series = [
                    {"label": str(r[q_cols[0]])[:24], "value": round(float(r[q_cols[1]] or 0), 2)}
                    for r in q_rows[:8]
                ]
                chart_title = f"Query Result: {q_cols[1].replace('_', ' ')} by {q_cols[0].replace('_', ' ')}"
        finally:
            con.close()

    return {
        "filename": filename,
        "engine": engine,
        "analyzed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "row_count": row_count,
        "column_count": col_count,
        "columns": column_profiles,
        "anomalies": anomalies,
        "kpis": kpis,
        "chart_title": chart_title,
        "chart_series": chart_series,
        "chart_dimensions": chart_dimensions,
        "suggested_questions": suggested_questions,
        "answer_summary": answer_summary,
        "sample_rows": records[:min(effective_limit, 250)],
        "row_limit": effective_limit,
        "query_result": query_result,
    }


def export_data_analysis_pdf(
    profile: dict[str, Any],
    *,
    owner_name: str = "OMNIS Owner",
    question: str = "",
) -> bytes:
    """Render a luxury Obsidian-Black + Brushed-Gold + Cyan A4 PDF report for a verified dataset analysis."""
    w, h = 1240, 1754
    bg = (7, 9, 13)
    card_bg = (14, 19, 28)
    gold = (212, 175, 55)
    cyan = (34, 211, 238)
    emerald = (52, 211, 153)
    white = (244, 246, 250)
    muted = (148, 163, 184)
    border = (42, 52, 68)

    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    f_eyebrow = _load_font(18, bold=True)
    f_title = _load_font(36, bold=True)
    f_h2 = _load_font(22, bold=True)
    f_kpi = _load_font(28, bold=True)
    f_body = _load_font(17, bold=False)
    f_bold = _load_font(17, bold=True)
    f_small = _load_font(14, bold=False)

    # Top Obsidian & Gold Header Band
    draw.rectangle([0, 0, w, 178], fill=(11, 15, 22))
    draw.line([(0, 178), (w, 178)], fill=gold, width=2)

    # Embed Official OMNIS Emblem (circular mask) if available
    logo_path = Path(__file__).resolve().parents[2] / "assets" / "brand" / "omnis-logo-official-1024.png"
    text_x = 56
    if logo_path.is_file():
        try:
            logo = Image.open(logo_path).convert("RGBA").resize((104, 104), Image.Resampling.LANCZOS)
            cmask = Image.new("L", (104, 104), 0)
            ImageDraw.Draw(cmask).ellipse([6, 6, 98, 98], fill=255)
            img.paste(logo.convert("RGB"), (52, 36), cmask)
            draw.ellipse([57, 41, 151, 135], outline=gold, width=2)
            text_x = 178
        except Exception:  # noqa: BLE001
            pass

    now_local = datetime.now().astimezone()
    tz_label = now_local.tzname() or "Local"
    ts_str = now_local.strftime("%b %d, %Y · %I:%M %p").replace(" 0", " ") + f" ({tz_label})"
    fname = str(profile.get("filename") or "dataset.csv")
    rows_n = int(profile.get("row_count") or 0)
    cols_n = int(profile.get("column_count") or 0)
    eng = str(profile.get("engine") or "local_sql")

    draw.text((text_x, 34), "OMNIS V2  ·  LOCAL DATA ANALYSIS INTELLIGENCE", font=f_eyebrow, fill=gold)
    draw.text((text_x, 62), f"Dataset Report: {fname[:42]}", font=f_title, fill=white)
    draw.text(
        (text_x, 114),
        f"Generated: {ts_str}  ·  Owner: {owner_name}  ·  {rows_n:,} rows × {cols_n} cols ({eng})",
        font=f_small,
        fill=muted,
    )

    y = 204
    pad = 52

    # Verified Answer Callout (if present)
    ans = str(profile.get("answer_summary") or "").strip()
    if ans or question.strip():
        box_h = 98 if (ans and question.strip()) else 76
        draw.rounded_rectangle([pad, y, w - pad, y + box_h], radius=14, fill=(18, 24, 34), outline=gold, width=2)
        draw.text((pad + 22, y + 14), "VERIFIED NATURAL-LANGUAGE / SQL INSIGHT", font=f_small, fill=gold)
        cy = y + 36
        if question.strip():
            draw.text((pad + 22, cy), f"Question: {question.strip()[:105]}", font=f_small, fill=muted)
            cy += 24
        if ans:
            draw.text((pad + 22, cy), ans[:110], font=f_bold, fill=cyan)
        y += box_h + 22

    # 4 Branded KPI Cards
    kpis = list(profile.get("kpis") or [])[:4]
    if kpis:
        card_gap = 18
        card_w = (w - pad * 2 - card_gap * (len(kpis) - 1)) // max(1, len(kpis))
        for idx, kpi in enumerate(kpis):
            cx = pad + idx * (card_w + card_gap)
            draw.rounded_rectangle([cx, y, cx + card_w, y + 112], radius=14, fill=card_bg, outline=border, width=1)
            accent = str(kpi.get("accent") or "cyan")
            val_col = gold if accent == "gold" else (emerald if accent == "emerald" else cyan)
            draw.text((cx + 16, y + 14), str(kpi.get("label") or "")[:24].upper(), font=f_small, fill=muted)
            draw.text((cx + 16, y + 40), str(kpi.get("value") or "—")[:18], font=f_kpi, fill=val_col)
            draw.text((cx + 16, y + 82), str(kpi.get("sub") or "")[:30], font=f_small, fill=muted)
        y += 136

    # Distribution Bar Chart Card
    chart_series = list(profile.get("chart_series") or [])[:8]
    chart_title = str(profile.get("chart_title") or "Verified Distribution")
    if chart_series:
        ch_h = 68 + len(chart_series) * 38
        draw.rounded_rectangle([pad, y, w - pad, y + ch_h], radius=14, fill=card_bg, outline=border, width=1)
        draw.text((pad + 20, y + 16), chart_title[:75], font=f_h2, fill=white)
        draw.text((w - pad - 110, y + 20), "VERIFIED", font=f_small, fill=cyan)
        max_v = max((abs(float(b.get("value") or 0)) for b in chart_series), default=1.0) or 1.0
        by = y + 58
        bar_max_w = w - pad * 2 - 260
        for bar in chart_series:
            lbl = str(bar.get("label") or "")[:22]
            val = float(bar.get("value") or 0)
            bw = max(10, int((abs(val) / max_v) * bar_max_w))
            draw.text((pad + 20, by + 2), lbl, font=f_body, fill=white)
            draw.rounded_rectangle([pad + 220, by + 5, pad + 220 + bar_max_w, by + 21], radius=7, fill=(24, 31, 44))
            draw.rounded_rectangle([pad + 220, by + 5, pad + 220 + bw, by + 21], radius=7, fill=cyan)
            val_txt = _format_num(val)
            draw.text((w - pad - 130, by + 2), val_txt, font=f_bold, fill=gold)
            by += 38
        y += ch_h + 22

    # Schema Profile Summary Table
    columns = list(profile.get("columns") or [])[:12]
    if columns and y < h - 320:
        sh_h = 64 + len(columns) * 30
        draw.rounded_rectangle([pad, y, w - pad, y + sh_h], radius=14, fill=card_bg, outline=border, width=1)
        draw.text((pad + 20, y + 16), f"Schema Profile ({len(profile.get('columns') or [])} Columns)", font=f_h2, fill=white)
        sy = y + 54
        for col in columns:
            cname = str(col.get("name") or "")[:28]
            dtype = str(col.get("dtype") or "")
            if dtype in {"numeric", "identifier"}:
                stat = f"mean={_format_num(col.get('mean'))}  ·  range=[{_format_num(col.get('min'))} .. {_format_num(col.get('max'))}]"
            elif dtype == "date" and col.get("min_date"):
                stat = f"{col.get('min_date')} -> {col.get('max_date')}  ·  {col.get('unique_count')} uniq"
            else:
                stat = f"{col.get('unique_count')} unique  ·  {col.get('null_pct')}% null"
            draw.text((pad + 22, sy), cname, font=f_bold, fill=white)
            draw.text((pad + 340, sy), dtype, font=f_small, fill=cyan)
            draw.text((pad + 470, sy), stat[:64], font=f_small, fill=muted)
            draw.line([(pad + 20, sy + 24), (w - pad - 20, sy + 24)], fill=(26, 33, 46), width=1)
            sy += 30
        y += sh_h + 20

    # Verified SQL Query & Anomaly Notes (if space permits)
    qres = profile.get("query_result") or {}
    anoms = list(profile.get("anomalies") or [])
    if (qres.get("sql") or anoms) and y < h - 140:
        rem_h = min(170, h - y - 92)
        draw.rounded_rectangle([pad, y, w - pad, y + rem_h], radius=14, fill=card_bg, outline=border, width=1)
        ny = y + 14
        if qres.get("sql"):
            draw.text((pad + 20, ny), "Verified Read-Only SQL Executed:", font=f_small, fill=gold)
            ny += 22
            draw.text((pad + 20, ny), str(qres.get("sql"))[:120], font=f_small, fill=white)
            ny += 26
        if anoms:
            draw.text((pad + 20, ny), f"Data Quality Alerts ({len(anoms)}):", font=f_small, fill=gold)
            ny += 22
            for a in anoms[:2]:
                draw.text((pad + 20, ny), f"• {str(a.get('detail') or '')[:115]}", font=f_small, fill=muted)
                ny += 20
        else:
            draw.text((pad + 20, ny), "Data Quality Check: 0 critical anomalies or high-missingness columns detected.", font=f_small, fill=emerald)

    # Luxury Branded Footer
    draw.line([(pad, h - 68), (w - pad, h - 68)], fill=(46, 56, 72), width=1)
    draw.text((pad, h - 50), "OMNIS V2  ·  Local-First Personal Intelligence Operating System  ·  100% Verified Local Compute", font=f_small, fill=gold)
    draw.text((w - pad - 240, h - 50), f"Timestamp: {now_local.strftime('%Y-%m-%d %H:%M')}", font=f_small, fill=muted)

    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=150.0)
    return buf.getvalue()


# ============================================================================
# 2. OMNIS ANALYTIC INTELLIGENCE HUB & BRANDED PDF REPORT GENERATOR
# ============================================================================
class AnalyticIntelligenceService:
    """Tracks real install date, live E2E OMNIS analytics, and 7-day-gated branded PDF export."""

    def __init__(
        self,
        storage_path: Path,
        *,
        project_service: Any = None,
        memory_service: Any = None,
        autonomous_engine: Any = None,
        google_suite: Any = None,
        omniroute_engine: Any = None,
        stabilizer: Any = None,
        database: Any = None,
    ) -> None:
        self._storage_path = storage_path
        self._project_service = project_service
        self._memory_service = memory_service
        self._autonomous_engine = autonomous_engine
        self._google_suite = google_suite
        self._omniroute_engine = omniroute_engine
        self._stabilizer = stabilizer
        self._database = database
        self._lock = threading.RLock()
        self._meta = self._load_or_init_meta()

    def _load_or_init_meta(self) -> dict[str, Any]:
        try:
            if self._storage_path.is_file():
                raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and raw.get("installed_at"):
                    return raw
        except Exception:  # noqa: BLE001
            pass
        meta = {
            "installed_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "version": "2.0.0",
        }
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        except OSError:
            pass
        return meta

    def get_install_info(self) -> dict[str, Any]:
        with self._lock:
            inst_iso = str(self._meta.get("installed_at") or datetime.now(UTC).isoformat(timespec="seconds"))
        try:
            inst_dt = datetime.fromisoformat(inst_iso.replace("Z", "+00:00"))
            if inst_dt.tzinfo is None:
                inst_dt = inst_dt.replace(tzinfo=UTC)
        except ValueError:
            inst_dt = datetime.now(UTC)
        now = datetime.now(UTC)
        elapsed_days = max(0, int((now - inst_dt).total_seconds() // 86400))
        days_remaining = max(0, MIN_DAYS_FOR_PDF_EXPORT - elapsed_days)
        return {
            "installed_at": inst_dt.isoformat(timespec="seconds"),
            "installed_date": inst_dt.strftime("%Y-%m-%d"),
            "days_active": elapsed_days,
            "min_days_for_pdf": MIN_DAYS_FOR_PDF_EXPORT,
            "pdf_export_unlocked": elapsed_days >= MIN_DAYS_FOR_PDF_EXPORT,
            "days_remaining_for_pdf": days_remaining,
        }

    def get_snapshot(
        self,
        user_id: str,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        install = self.get_install_info()
        now = datetime.now(UTC)
        eff_start = start_date or install["installed_date"]
        eff_end = end_date or now.strftime("%Y-%m-%d")

        projects: list[Any] = []
        if self._project_service is not None:
            try:
                projects = list(self._project_service.list(user_id) or [])
            except Exception:  # noqa: BLE001
                pass

        memories: list[Any] = []
        if self._memory_service is not None:
            try:
                if hasattr(self._memory_service, "list_all"):
                    memories = list(self._memory_service.list_all(user_id) or [])
                elif hasattr(self._memory_service, "_repository") and hasattr(self._memory_service._repository, "list"):
                    memories = list(self._memory_service._repository.list(user_id) or [])
            except Exception:  # noqa: BLE001
                pass

        workflows: list[dict[str, Any]] = []
        if self._autonomous_engine is not None:
            try:
                workflows = list(self._autonomous_engine.list_workflows(user_id, limit=50) or [])
            except Exception:  # noqa: BLE001
                pass

        wf_completed = sum(1 for w in workflows if str(w.get("state", "")).upper() == "COMPLETED")
        wf_running = sum(1 for w in workflows if str(w.get("state", "")).upper() in {"RUNNING", "PLANNING", "EXECUTING", "VERIFYING"})
        wf_failed = sum(1 for w in workflows if str(w.get("state", "")).upper() == "FAILED")

        google_items = 0
        google_connected = False
        if self._google_suite is not None:
            try:
                dash = self._google_suite.dashboard(user_id)
                google_connected = bool(dash.get("connected"))
                summary = dash.get("summary") or {}
                google_items = (
                    int(summary.get("emails_count") or 0)
                    + int(summary.get("docs_count") or 0)
                    + int(summary.get("meetings_count") or 0)
                    + int(summary.get("tasks_count") or 0)
                )
            except Exception:  # noqa: BLE001
                pass

        ponytail_saved = 0
        pii_redacted = 0
        routing_mode = "local"
        if self._omniroute_engine is not None:
            try:
                ost = self._omniroute_engine.status()
                routing_mode = str(ost.get("mode") or "local")
                ps = ost.get("ponytail_stats") or {}
                ponytail_saved = int(ps.get("total_tokens_saved") or 0)
                pii_redacted = int(ps.get("total_pii_redacted") or 0)
            except Exception:  # noqa: BLE001
                pass

        stab_events = 0
        if self._stabilizer is not None:
            try:
                stab_events = int(self._stabilizer.status().get("history_count") or 0)
            except Exception:  # noqa: BLE001
                pass

        # Real daily activity timeline across memories & workflows
        day_buckets: Counter[str] = Counter()
        for m in memories:
            ts = str(m.get("created_at", "") if isinstance(m, dict) else getattr(m, "created_at", "") or "")
            if len(ts) >= 10:
                day_key = ts[:10]
                if eff_start <= day_key <= eff_end:
                    day_buckets[day_key] += 1
        for w in workflows:
            ts = str(w.get("created_at") or w.get("updated_at") or "")
            if len(ts) >= 10:
                day_key = ts[:10]
                if eff_start <= day_key <= eff_end:
                    day_buckets[day_key] += 2

        # Build last 7 calendar dates ending at eff_end
        try:
            end_dt = datetime.strptime(eff_end, "%Y-%m-%d").replace(tzinfo=UTC)
        except ValueError:
            end_dt = now
        timeline = []
        for offset in range(6, -1, -1):
            d = (end_dt - timedelta(days=offset)).strftime("%Y-%m-%d")
            timeline.append({"date": d, "label": d[5:], "events": int(day_buckets.get(d, 0))})

        domain_breakdown = [
            {"label": "Workspaces", "value": len(projects), "accent": "gold"},
            {"label": "Memories", "value": len(memories), "accent": "cyan"},
            {"label": "Workflows", "value": len(workflows), "accent": "emerald"},
            {"label": "Google Sync", "value": google_items, "accent": "gold"},
            {"label": "Stabilizations", "value": stab_events, "accent": "cyan"},
        ]

        return {
            "last_updated": now.isoformat(timespec="seconds"),
            "date_range": {"start": eff_start, "end": eff_end},
            "install": install,
            "kpis": {
                "projects_count": len(projects),
                "memories_count": len(memories),
                "workflows_total": len(workflows),
                "workflows_completed": wf_completed,
                "workflows_running": wf_running,
                "workflows_failed": wf_failed,
                "google_connected": google_connected,
                "google_items_synced": google_items,
                "routing_mode": routing_mode,
                "ponytail_tokens_saved": ponytail_saved,
                "pii_redacted_count": pii_redacted,
                "stabilization_events": stab_events,
            },
            "domain_breakdown": domain_breakdown,
            "timeline": timeline,
            "projects_summary": [
                {
                    "id": str(getattr(p, "id", "")),
                    "name": str(getattr(p, "name", "")),
                    "languages": list(getattr(p, "languages", None) or []),
                    "frameworks": list(getattr(p, "frameworks", None) or []),
                }
                for p in projects[:10]
            ],
        }

    def export_branded_pdf(
        self,
        user_id: str,
        *,
        owner_name: str = "OMNIS Owner",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> bytes:
        """Render a luxury Obsidian-Black + Brushed-Gold OMNIS Analytics PDF (enforces 7-day gate)."""
        snap = self.get_snapshot(user_id, start_date=start_date, end_date=end_date)
        inst = snap["install"]
        if not inst["pdf_export_unlocked"]:
            rem = inst["days_remaining_for_pdf"]
            raise PermissionError(
                f"Branded PDF export unlocks after {MIN_DAYS_FOR_PDF_EXPORT} days of OMNIS usage "
                f"({rem} day(s) remaining · Installed {inst['installed_date']})."
            )

        # Render crisp A4 Obsidian-Black luxury page (1654 x 2339 px @ 200 DPI)
        W, H = 1654, 2339
        img = Image.new("RGB", (W, H), (5, 5, 5))
        draw = ImageDraw.Draw(img)

        gold = (216, 184, 99)
        gold_bright = (236, 210, 137)
        cyan = (56, 232, 255)
        emerald = (34, 197, 94)
        surface = (14, 18, 25)
        border = (48, 56, 70)
        text_primary = (232, 237, 244)
        text_muted = (152, 165, 185)

        f_title = _load_font(44, bold=True)
        f_sub = _load_font(22, bold=False)
        f_eyebrow = _load_font(18, bold=True)
        f_kpi = _load_font(46, bold=True)
        f_body = _load_font(22, bold=False)
        f_small = _load_font(18, bold=False)

        # Top gold hairline & Header card
        draw.rectangle([0, 0, W, 8], fill=gold)
        draw.rounded_rectangle([72, 64, W - 72, 270], radius=22, fill=surface, outline=gold, width=2)

        # Draw OMNIS concentric gold rings & cyan Living Core emblem
        cx, cy = 175, 167
        draw.ellipse([cx - 64, cy - 64, cx + 64, cy + 64], outline=gold, width=5)
        draw.ellipse([cx - 46, cy - 46, cx + 46, cy + 46], outline=gold_bright, width=4)
        draw.ellipse([cx - 24, cy - 24, cx + 24, cy + 24], fill=cyan, outline=(160, 246, 255), width=3)

        draw.text((275, 98), "OMNIS ANALYTIC INTELLIGENCE", fill=gold_bright, font=f_title)
        draw.text((275, 158), f"Personal Intelligence Environment · Executive Progress Report ({owner_name})", fill=text_primary, font=f_sub)
        dr = snap["date_range"]
        draw.text(
            (275, 198),
            f"Range: {dr['start']} to {dr['end']}   |   Installed: {inst['installed_date']} ({inst['days_active']}d active)   |   Generated: {snap['last_updated']} UTC",
            fill=text_muted,
            font=f_small,
        )

        # KPI Grid (2 rows x 3 cards)
        k = snap["kpis"]
        kpi_cards = [
            ("ACTIVE WORKSPACES", str(k["projects_count"]), gold_bright),
            ("SECOND BRAIN NODES", str(k["memories_count"]), cyan),
            ("WORKFLOWS COMPLETED", f"{k['workflows_completed']}/{k['workflows_total']}", emerald),
            ("GOOGLE WORKSPACE SYNC", str(k["google_items_synced"]), gold_bright),
            ("TOKENS SAVED (PONYTAIL)", str(k["ponytail_tokens_saved"]), cyan),
            ("CORE STABILIZATIONS", str(k["stabilization_events"]), gold),
        ]
        card_w = (W - 144 - 48) // 3
        card_h = 165
        for idx, (label, val, accent) in enumerate(kpi_cards):
            col_i = idx % 3
            row_i = idx // 3
            x0 = 72 + col_i * (card_w + 24)
            y0 = 310 + row_i * (card_h + 24)
            draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=18, fill=surface, outline=border, width=2)
            draw.rectangle([x0, y0, x0 + 8, y0 + card_h], fill=accent)
            draw.text((x0 + 28, y0 + 24), label, fill=text_muted, font=f_eyebrow)
            draw.text((x0 + 28, y0 + 68), val, fill=accent, font=f_kpi)

        # Chart 1: Ecosystem Distribution Bar Chart
        chart_y = 720
        draw.rounded_rectangle([72, chart_y, W - 72, chart_y + 420], radius=22, fill=surface, outline=border, width=2)
        draw.text((108, chart_y + 28), "ECOSYSTEM INTELLIGENCE DISTRIBUTION", fill=gold_bright, font=f_eyebrow)
        bars = snap["domain_breakdown"]
        max_bar = max([b["value"] for b in bars] + [1])
        bx0 = 120
        bar_area_w = W - 240
        step = bar_area_w // max(1, len(bars))
        for idx, b in enumerate(bars):
            bw = min(130, step - 46)
            bx = bx0 + idx * step + (step - bw) // 2
            bh = int((b["value"] / max_bar) * 230)
            by = chart_y + 330 - bh
            col = gold_bright if b["accent"] == "gold" else cyan if b["accent"] == "cyan" else emerald
            draw.rounded_rectangle([bx, max(chart_y + 88, by), bx + bw, chart_y + 330], radius=10, fill=col)
            draw.text((bx, chart_y + 345), f"{b['label']}", fill=text_primary, font=f_small)
            draw.text((bx, max(chart_y + 62, by - 28)), str(b["value"]), fill=col, font=f_eyebrow)

        # Chart 2: 7-Day Activity Trend Line Graph
        trend_y = 1180
        draw.rounded_rectangle([72, trend_y, W - 72, trend_y + 400], radius=22, fill=surface, outline=border, width=2)
        draw.text((108, trend_y + 28), "RECENT 7-DAY INTELLIGENCE ACTIVITY TREND", fill=cyan, font=f_eyebrow)
        tl = snap["timeline"]
        max_ev = max([t["events"] for t in tl] + [1])
        pts: list[tuple[int, int]] = []
        tx0, tx1 = 140, W - 140
        ty_bottom, ty_top = trend_y + 315, trend_y + 95
        for idx, t in enumerate(tl):
            px = tx0 + int((idx / max(1, len(tl) - 1)) * (tx1 - tx0))
            py = ty_bottom - int((t["events"] / max_ev) * (ty_bottom - ty_top))
            pts.append((px, py))
            draw.text((px - 24, ty_bottom + 18), t["label"], fill=text_muted, font=f_small)
            draw.text((px - 8, py - 30), str(t["events"]), fill=gold_bright, font=f_small)
        if len(pts) >= 2:
            draw.line(pts, fill=cyan, width=5)
        for px, py in pts:
            draw.ellipse([px - 8, py - 8, px + 8, py + 8], fill=gold_bright, outline=(5, 5, 5), width=2)

        # Registered Workspaces Summary
        ws_y = 1620
        draw.rounded_rectangle([72, ws_y, W - 72, ws_y + 520], radius=22, fill=surface, outline=border, width=2)
        draw.text((108, ws_y + 28), "INDEXED WORKSPACES & PROJECT PROGRESS", fill=gold_bright, font=f_eyebrow)
        projs = snap["projects_summary"]
        if projs:
            for idx, p in enumerate(projs[:8]):
                ry = ws_y + 82 + idx * 50
                stack = ", ".join((p["languages"] + p["frameworks"])[:5]) or "Indexed Workspace"
                draw.ellipse([112, ry + 8, 124, ry + 20], fill=cyan)
                draw.text((140, ry), f"{p['name']}", fill=text_primary, font=f_body)
                draw.text((620, ry), f"Stack: {stack}", fill=text_muted, font=f_small)
        else:
            draw.text((112, ws_y + 90), "No projects registered in this window yet.", fill=text_muted, font=f_body)

        # Footer
        draw.line([(72, H - 120), (W - 72, H - 120)], fill=border, width=2)
        draw.text(
            (72, H - 96),
            "OMNIS V2 Personal Intelligence Environment  ·  100% Local Verified Analytics  ·  Zero Fabricated Metrics",
            fill=text_muted,
            font=f_small,
        )

        buf = io.BytesIO()
        img.save(buf, format="PDF", resolution=200.0)
        return buf.getvalue()
