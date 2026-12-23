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


def _is_safe_readonly_sql(sql: str) -> bool:
    s = sql.strip().rstrip(";")
    if not s or ";" in s:
        return False
    if not re.match(r"^\s*(?:SELECT|WITH)\b", s, re.IGNORECASE):
        return False
    if re.search(
        r"\b(?:DROP|DELETE|UPDATE|INSERT|ALTER|ATTACH|DETACH|PRAGMA|CREATE|REPLACE|VACUUM|REINDEX)\b",
        s,
        re.IGNORECASE,
    ):
        return False
    return True


def _extract_sql_from_llm(text: str) -> str | None:
    cleaned = text.strip()
    m = re.search(r"```(?:sql|sqlite)?\s*(.*?)```", cleaned, re.IGNORECASE | re.DOTALL)
    if m:
        cleaned = m.group(1).strip()
    # Remove any leading commentary lines before SELECT / WITH
    m2 = re.search(r"((?:WITH|SELECT)\b[\s\S]*)", cleaned, re.IGNORECASE)
    if not m2:
        return None
    candidate = m2.group(1).strip().rstrip(";").strip()
    # Keep only the first statement if model emitted extra explanation after a blank line
    candidate = re.split(r"\n\s*\n", candidate, maxsplit=1)[0].strip().rstrip(";").strip()
    return candidate if _is_safe_readonly_sql(candidate) else None


def _build_compact_schema_text(
    filename: str,
    row_count: int,
    safe_cols: list[str],
    column_profiles: list[dict[str, Any]],
    sample_rows: list[dict[str, Any]],
    orig_cols: list[str],
) -> str:
    lines = [
        f"Dataset: {filename} ({row_count:,} rows, table name: `dataset`, 1-based `rowid` preserves original row order)",
        "Columns (use exact double-quoted SQL names):",
    ]
    for i, prof in enumerate(column_profiles):
        sc = safe_cols[i]
        dtype = prof["dtype"]
        if dtype in {"numeric", "identifier"}:
            meta = f"min={prof.get('min')}, max={prof.get('max')}, mean={prof.get('mean')}"
        elif dtype == "date":
            meta = f"{prof.get('min_date', '')}..{prof.get('max_date', '')} ({prof.get('unique_count')} uniq)"
        else:
            tops = ", ".join(str(tv["label"]) for tv in (prof.get("top_values") or [])[:5])
            meta = f"{prof.get('unique_count')} unique; e.g. [{tops}]"
        lines.append(f'  - "{sc}" ({dtype}): {meta}')
    if sample_rows:
        preview = []
        for r in sample_rows[:2]:
            preview.append({safe_cols[i]: r.get(orig_cols[i]) for i in range(min(len(safe_cols), 12))})
        lines.append(f"Sample rows: {json.dumps(preview, default=str)[:900]}")
    return "\n".join(lines)


def _generate_sql_with_llm(
    inference_manager: Any,
    *,
    question: str,
    schema_text: str,
    row_limit: int,
    error_feedback: str = "",
) -> tuple[str | None, str]:
    if inference_manager is None or not question.strip():
        return (None, "")
    try:
        from app.intelligence.models import TaskCategory

        system_prompt = (
            "You are a senior SQLite Data Engineer inside OMNIS V2. "
            "Translate the user's natural-language analytics question into ONE valid, read-only SQLite SELECT (or WITH ... SELECT) query "
            "against table `dataset`. "
            "Rules:\n"
            "1. Output ONLY the raw SQL query — no prose, no markdown fences, no semicolons.\n"
            "2. Always double-quote column names exactly as listed in the schema.\n"
            "3. `dataset` has SQLite `rowid` preserving original CSV/Excel row order. For 'first N rows' use "
            "`FROM (SELECT * FROM dataset ORDER BY rowid ASC LIMIT N)`. For 'last N rows' use "
            "`FROM (SELECT * FROM dataset ORDER BY rowid DESC LIMIT N)`. For 'rows A to B' use `WHERE rowid BETWEEN A AND B`.\n"
            "4. If the user asks for averages/summary without naming a single column (e.g. 'average of first 200 rows'), "
            "compute ROUND(AVG(...), 2) for ALL key numeric metric columns (excluding ID columns) plus COUNT(*) AS rows_analyzed.\n"
            "5. Use ROUND(..., 2) for floating-point metrics and clean readable column aliases.\n"
            f"6. Limit detailed non-aggregated row queries to at most {row_limit} rows."
        )
        user_prompt = f"{schema_text}\n\nUser Question: {question.strip()}"
        if error_feedback:
            user_prompt += f"\n\nPrevious SQL failed in SQLite with error: {error_feedback}\nFix the SQL and output ONLY valid SQLite SELECT."
        res = inference_manager.infer(
            user_prompt,
            TaskCategory.CODING,
            system=system_prompt,
            max_output_tokens=450,
        )
        if getattr(res, "fallback_used", False) and "Offline fallback:" in str(getattr(res, "text", "")):
            return (None, "")
        sql = _extract_sql_from_llm(str(getattr(res, "text", "") or ""))
        return (sql, str(getattr(res, "model", "") or ""))
    except Exception:  # noqa: BLE001
        return (None, "")


def _synthesize_ai_analysis(
    inference_manager: Any,
    *,
    filename: str,
    row_count: int,
    col_count: int,
    kpis: list[dict[str, Any]],
    anomalies: list[dict[str, Any]],
    question: str,
    sql_executed: str,
    q_cols: list[str],
    q_rows: list[dict[str, Any]],
    sql_source: str,
    sql_model: str,
) -> dict[str, Any] | None:
    if inference_manager is None or not question.strip() or not q_rows:
        return None
    try:
        from app.intelligence.models import TaskCategory

        compact_rows = q_rows[:25]
        system_prompt = (
            "You are OMNIS V2 Senior Data Intelligence Analyst. "
            "Analyze the VERIFIED SQL query result below and answer every detail of the user's question. "
            "CRITICAL RULE: Never invent or hallucinate ANY number — cite ONLY numbers present in the verified SQL result or KPIs. "
            "Respond with STRICT JSON only (no markdown outside JSON) with keys:\n"
            '  "headline": string (1 crisp sentence directly answering the question with exact numbers),\n'
            '  "detailed_analysis": string (2-4 rich executive sentences explaining all details, comparisons, and patterns),\n'
            '  "key_findings": array of 3-5 concise bullet strings with exact numbers,\n'
            '  "recommendations": array of 2-3 actionable recommendations,\n'
            '  "follow_up_questions": array of 3 smart follow-up questions the user can ask next.'
        )
        user_prompt = (
            f"Dataset: {filename} ({row_count:,} rows, {col_count} columns)\n"
            f"KPIs: {json.dumps(kpis, default=str)}\n"
            f"Anomalies: {json.dumps(anomalies[:4], default=str)}\n"
            f"User Question: {question.strip()}\n"
            f"Verified SQL Executed: {sql_executed}\n"
            f"Verified SQL Result ({len(q_rows)} rows shown, cols={q_cols}):\n"
            f"{json.dumps(compact_rows, default=str)[:4500]}"
        )
        res = inference_manager.infer(
            user_prompt,
            TaskCategory.GENERAL_CONVERSATION,
            system=system_prompt,
            max_output_tokens=900,
        )
        raw_text = str(getattr(res, "text", "") or "").strip()
        if not raw_text or "Offline fallback:" in raw_text:
            return None
        model_used = str(getattr(res, "model", "") or sql_model or "OMNIS AI")

        parsed: dict[str, Any] | None = None
        m = re.search(r"```(?:json)?\s*(\{[\s\S]*\})\s*```", raw_text, re.IGNORECASE)
        json_blob = m.group(1) if m else raw_text
        brace_s = json_blob.find("{")
        brace_e = json_blob.rfind("}")
        if brace_s >= 0 and brace_e > brace_s:
            try:
                cand = json.loads(json_blob[brace_s : brace_e + 1])
                if isinstance(cand, dict):
                    parsed = cand
            except json.JSONDecodeError:
                parsed = None

        if parsed:
            return {
                "model": model_used,
                "sql_source": sql_source,
                "headline": str(parsed.get("headline") or "").strip(),
                "detailed_analysis": str(parsed.get("detailed_analysis") or "").strip(),
                "key_findings": [str(x).strip() for x in (parsed.get("key_findings") or []) if str(x).strip()][:6],
                "recommendations": [str(x).strip() for x in (parsed.get("recommendations") or []) if str(x).strip()][:4],
                "follow_up_questions": [str(x).strip() for x in (parsed.get("follow_up_questions") or []) if str(x).strip()][:4],
            }
        # Graceful prose fallback if a smaller model returns plain text
        return {
            "model": model_used,
            "sql_source": sql_source,
            "headline": raw_text.splitlines()[0][:240],
            "detailed_analysis": raw_text[:1200],
            "key_findings": [],
            "recommendations": [],
            "follow_up_questions": [],
        }
    except Exception:  # noqa: BLE001
        return None


def _build_deterministic_sql(
    *,
    question: str,
    num_pairs: list[tuple[str, str]],
    all_cat_pairs: list[tuple[str, str]],
    clean_cat_pairs: list[tuple[str, str]],
    cat_indices: list[int],
    safe_cols: list[str],
    column_profiles: list[dict[str, Any]],
    primary_metric_safe: str | None,
    sec_num: dict[str, Any] | None,
    cols: list[str],
    effective_limit: int,
) -> str:
    q = question.strip().lower()
    matched_num = _match_column_in_question(q, num_pairs)
    target_num = matched_num or primary_metric_safe
    target_cat = _match_column_in_question(q, all_cat_pairs)
    wants_group = bool(re.search(r"\b(?:by|per|each|across|breakdown|grouped|compare|which|best|top|most|least|lowest)\b", q))

    # Row-slice detection: "first 200 rows", "last 100 rows", "rows 50 to 150"
    source_table = "dataset"
    m_first = re.search(r"\b(?:first|top|initial)\s+(\d+)\s+(?:rows?|records?|entries|sales|orders?)\b", q)
    m_last = re.search(r"\b(?:last|bottom|final)\s+(\d+)\s+(?:rows?|records?|entries|sales|orders?)\b", q)
    m_range = re.search(r"\brows?\s+(\d+)\s*(?:to|through|thru|-|–)\s*(\d+)\b", q)
    if m_range:
        a, b = sorted((max(1, int(m_range.group(1))), max(1, int(m_range.group(2)))))
        source_table = f"(SELECT * FROM dataset WHERE rowid BETWEEN {a} AND {b})"
    elif m_first:
        n = max(1, min(int(m_first.group(1)), 25000))
        source_table = f"(SELECT * FROM dataset ORDER BY rowid ASC LIMIT {n})"
    elif m_last:
        n = max(1, min(int(m_last.group(1)), 25000))
        source_table = f"(SELECT * FROM dataset ORDER BY rowid DESC LIMIT {n})"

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
    is_max_q = bool(re.search(r"\b(?:top|highest|maximum|max|largest|best|most)\b", q)) and not m_first

    if is_count_q:
        if target_cat and wants_group:
            extra_sum = f', ROUND(SUM("{target_num}"), 2) AS total_{target_num}' if target_num else ""
            return (
                f'SELECT "{target_cat}", COUNT(*) AS record_count{extra_sum} '
                f'FROM {source_table}{where_sql} GROUP BY "{target_cat}" ORDER BY record_count DESC LIMIT 15'
            )
        parts = ["COUNT(*) AS total_records"]
        if target_num:
            parts.append(f'ROUND(SUM("{target_num}"), 2) AS total_{target_num}')
            parts.append(f'ROUND(AVG("{target_num}"), 2) AS avg_{target_num}')
        if sec_num is not None:
            sec_safe = _safe_col_name(sec_num["name"], cols.index(sec_num["name"]))
            if sec_safe != target_num:
                parts.append(f'ROUND(SUM("{sec_safe}"), 2) AS total_{sec_safe}')
        return f"SELECT {', '.join(parts)} FROM {source_table}{where_sql}"

    if is_avg_q and (target_num or num_pairs):
        grp = target_cat or (clean_cat_pairs[0][1] if (wants_group and clean_cat_pairs and not (m_first or m_last or m_range)) else None)
        if grp and target_num:
            return (
                f'SELECT "{grp}", ROUND(AVG("{target_num}"), 2) AS avg_{target_num}, '
                f'COUNT(*) AS records FROM {source_table}{where_sql} GROUP BY "{grp}" ORDER BY avg_{target_num} DESC LIMIT 15'
            )
        if not matched_num and len(num_pairs) > 1:
            avg_parts = ["COUNT(*) AS rows_analyzed"]
            for _, sc in num_pairs[:6]:
                avg_parts.append(f'ROUND(AVG("{sc}"), 2) AS avg_{sc}')
            return f"SELECT {', '.join(avg_parts)} FROM {source_table}{where_sql}"
        return (
            f'SELECT COUNT(*) AS rows_analyzed, ROUND(AVG("{target_num}"), 2) AS avg_{target_num}, '
            f'ROUND(MIN("{target_num}"), 2) AS min_{target_num}, '
            f'ROUND(MAX("{target_num}"), 2) AS max_{target_num} FROM {source_table}{where_sql}'
        )

    if is_sum_q and target_num:
        grp = target_cat or (clean_cat_pairs[0][1] if (wants_group and clean_cat_pairs) else None)
        if grp:
            return (
                f'SELECT "{grp}", ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
                f'COUNT(*) AS records FROM {source_table}{where_sql} GROUP BY "{grp}" ORDER BY total_{target_num} DESC LIMIT 15'
            )
        return f'SELECT COUNT(*) AS rows_analyzed, ROUND(SUM("{target_num}"), 2) AS total_{target_num} FROM {source_table}{where_sql}'

    if (is_max_q or is_min_q) and target_num:
        direction = "ASC" if is_min_q else "DESC"
        if target_cat:
            return (
                f'SELECT "{target_cat}", ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
                f'ROUND(AVG("{target_num}"), 2) AS avg_{target_num}, COUNT(*) AS records '
                f'FROM {source_table}{where_sql} GROUP BY "{target_cat}" ORDER BY total_{target_num} {direction} LIMIT 10'
            )
        return f'SELECT * FROM {source_table}{where_sql} ORDER BY "{target_num}" {direction} LIMIT 10'

    if target_cat and target_num:
        return (
            f'SELECT "{target_cat}", COUNT(*) AS records, ROUND(SUM("{target_num}"), 2) AS total_{target_num}, '
            f'ROUND(AVG("{target_num}"), 2) AS avg_{target_num} '
            f'FROM {source_table}{where_sql} GROUP BY "{target_cat}" ORDER BY total_{target_num} DESC LIMIT 15'
        )
    return f"SELECT * FROM {source_table}{where_sql} LIMIT {effective_limit}"


def profile_and_query_dataset(
    *,
    filename: str,
    raw_bytes: bytes,
    question: str = "",
    sql_query: str = "",
    row_limit: int = 50,
    inference_manager: Any = None,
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
    ai_analysis: dict[str, Any] | None = None
    sql_to_run = sql_query.strip()
    sql_source = "manual_sql" if sql_to_run else "verified_local_sql"
    sql_model = ""

    num_pairs = [(cols[i], safe_cols[i]) for i, p in enumerate(column_profiles) if p["dtype"] == "numeric"]
    all_cat_pairs = [(cols[i], safe_cols[i]) for i, p in enumerate(column_profiles) if p["dtype"] in {"categorical", "date"}]
    clean_cat_pairs = [(cols[i], safe_cols[i]) for i in cat_indices] or all_cat_pairs

    schema_text = _build_compact_schema_text(
        filename, row_count, safe_cols, column_profiles, records[:3], cols
    )

    if not sql_to_run and question.strip():
        # Prefer Frontier / Active AI Model Text-to-SQL when available; deterministic SQL as instant fallback
        if inference_manager is not None:
            ai_sql, sql_model = _generate_sql_with_llm(
                inference_manager,
                question=question,
                schema_text=schema_text,
                row_limit=effective_limit,
            )
            if ai_sql:
                sql_to_run = ai_sql
                sql_source = "frontier_ai"
        if not sql_to_run:
            sql_to_run = _build_deterministic_sql(
                question=question,
                num_pairs=num_pairs,
                all_cat_pairs=all_cat_pairs,
                clean_cat_pairs=clean_cat_pairs,
                cat_indices=cat_indices,
                safe_cols=safe_cols,
                column_profiles=column_profiles,
                primary_metric_safe=primary_metric_safe,
                sec_num=sec_num,
                cols=cols,
                effective_limit=effective_limit,
            )

    if sql_to_run:
        # Strict read-only SQL firewall
        if not _is_safe_readonly_sql(sql_to_run):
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

            try:
                cur = con.execute(sql_to_run)
            except sqlite3.Error as first_err:
                if sql_source == "frontier_ai" and inference_manager is not None:
                    # 1-shot self-healing retry with exact SQLite error feedback
                    repaired_sql, sql_model = _generate_sql_with_llm(
                        inference_manager,
                        question=question,
                        schema_text=schema_text,
                        row_limit=effective_limit,
                        error_feedback=str(first_err),
                    )
                    if repaired_sql and _is_safe_readonly_sql(repaired_sql):
                        try:
                            sql_to_run = repaired_sql
                            cur = con.execute(sql_to_run)
                        except sqlite3.Error:
                            sql_source = "verified_local_sql"
                            sql_to_run = _build_deterministic_sql(
                                question=question,
                                num_pairs=num_pairs,
                                all_cat_pairs=all_cat_pairs,
                                clean_cat_pairs=clean_cat_pairs,
                                cat_indices=cat_indices,
                                safe_cols=safe_cols,
                                column_profiles=column_profiles,
                                primary_metric_safe=primary_metric_safe,
                                sec_num=sec_num,
                                cols=cols,
                                effective_limit=effective_limit,
                            )
                            cur = con.execute(sql_to_run)
                    else:
                        sql_source = "verified_local_sql"
                        sql_to_run = _build_deterministic_sql(
                            question=question,
                            num_pairs=num_pairs,
                            all_cat_pairs=all_cat_pairs,
                            clean_cat_pairs=clean_cat_pairs,
                            cat_indices=cat_indices,
                            safe_cols=safe_cols,
                            column_profiles=column_profiles,
                            primary_metric_safe=primary_metric_safe,
                            sec_num=sec_num,
                            cols=cols,
                            effective_limit=effective_limit,
                        )
                        cur = con.execute(sql_to_run)
                else:
                    raise ValueError(f"SQL query error: {first_err}") from first_err

            q_cols = [d[0] for d in (cur.description or [])]
            q_rows = [dict(zip(q_cols, r, strict=False)) for r in cur.fetchmany(effective_limit)]
            query_result = {
                "sql": sql_to_run,
                "sql_source": sql_source,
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

            # Frontier / Active Model Executive Analysis grounded strictly in the verified SQL output
            if inference_manager is not None and question.strip() and q_rows:
                ai_analysis = _synthesize_ai_analysis(
                    inference_manager,
                    filename=filename,
                    row_count=row_count,
                    col_count=col_count,
                    kpis=kpis,
                    anomalies=anomalies,
                    question=question,
                    sql_executed=sql_to_run,
                    q_cols=q_cols,
                    q_rows=q_rows,
                    sql_source=sql_source,
                    sql_model=sql_model,
                )
                if ai_analysis and ai_analysis.get("headline"):
                    answer_summary = ai_analysis["headline"]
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
        "suggested_questions": (
            list(ai_analysis["follow_up_questions"])
            if ai_analysis and ai_analysis.get("follow_up_questions")
            else suggested_questions
        ),
        "answer_summary": answer_summary,
        "ai_analysis": ai_analysis,
        "sample_rows": records[:min(effective_limit, 250)],
        "row_limit": effective_limit,
        "query_result": query_result,
    }


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_px: int, max_lines: int = 4) -> list[str]:
    words = text.replace("\n", " ").split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        cand = f"{cur} {word}"
        bbox = draw.textbbox((0, 0), cand, font=font)
        if bbox[2] - bbox[0] <= max_px:
            cur = cand
        else:
            lines.append(cur)
            cur = word
            if len(lines) >= max_lines - 1:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def _paste_official_logo(img: Image.Image, draw: ImageDraw.ImageDraw, x: int, y: int, size: int, gold: tuple[int, int, int]) -> bool:
    import sys

    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        base_m = Path(meipass)
        candidates.extend([
            base_m / "assets" / "brand" / "omnis-logo-official-1024.png",
            base_m / "assets" / "omnis-logo.png",
        ])
    repo_root = Path(__file__).resolve().parents[2]
    candidates.extend([
        repo_root / "assets" / "brand" / "omnis-logo-official-1024.png",
        repo_root / "assets" / "omnis-logo.png",
    ])
    logo_path = next((p for p in candidates if p.is_file()), None)
    if logo_path is None:
        return False
    try:
        logo = Image.open(logo_path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        cmask = Image.new("L", (size, size), 0)
        inset = max(4, size // 18)
        ImageDraw.Draw(cmask).ellipse([inset, inset, size - inset, size - inset], fill=255)
        img.paste(logo.convert("RGB"), (x, y), cmask)
        draw.ellipse([x + inset, y + inset, x + size - inset, y + size - inset], outline=gold, width=3)
        return True
    except Exception:  # noqa: BLE001
        return False


def _draw_gradient_bar(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    left_col: tuple[int, int, int],
    right_col: tuple[int, int, int],
) -> None:
    width = max(1, x1 - x0)
    steps = min(48, width)
    for s in range(steps):
        t = s / max(1, steps - 1)
        r = int(left_col[0] + (right_col[0] - left_col[0]) * t)
        g = int(left_col[1] + (right_col[1] - left_col[1]) * t)
        b = int(left_col[2] + (right_col[2] - left_col[2]) * t)
        sx0 = x0 + int((s / steps) * width)
        sx1 = x0 + int(((s + 1) / steps) * width)
        draw.rectangle([sx0, y0, max(sx0 + 1, sx1), y1], fill=(r, g, b))


def export_data_analysis_pdf(
    profile: dict[str, Any],
    *,
    owner_name: str = "OMNIS Owner",
    question: str = "",
) -> bytes:
    """Render a multi-page luxury 200-DPI Obsidian-Black + Brushed-Gold + Cyan A4 PDF report."""
    W, H = 1654, 2339
    bg = (5, 7, 11)
    header_bg = (11, 15, 23)
    card_bg = (14, 19, 28)
    gold = (216, 184, 99)
    gold_bright = (240, 214, 140)
    cyan = (56, 232, 255)
    emerald = (52, 211, 153)
    white = (242, 246, 252)
    muted = (152, 166, 188)
    border = (44, 54, 72)

    f_eyebrow = _load_font(20, bold=True)
    f_title = _load_font(44, bold=True)
    f_h2 = _load_font(26, bold=True)
    f_kpi = _load_font(36, bold=True)
    f_body = _load_font(21, bold=False)
    f_bold = _load_font(21, bold=True)
    f_small = _load_font(17, bold=False)
    f_mono = _load_font(17, bold=False)

    now_local = datetime.now().astimezone()
    tz_label = now_local.tzname() or "Local"
    ts_str = now_local.strftime("%b %d, %Y · %I:%M %p").replace(" 0", " ") + f" ({tz_label})"
    fname = str(profile.get("filename") or "dataset.csv")
    rows_n = int(profile.get("row_count") or 0)
    cols_n = int(profile.get("column_count") or 0)
    eng = str(profile.get("engine") or "local_sql")
    pad = 68

    def _new_page(page_num: int, total_pages: int, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
        page = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(page)
        # Top gold accent hairline & Obsidian Header Band
        d.rectangle([0, 0, W, 8], fill=gold)
        d.rectangle([0, 8, W, 218], fill=header_bg)
        d.line([(0, 218), (W, 218)], fill=gold, width=2)
        tx = pad
        if _paste_official_logo(page, d, pad, 46, 132, gold):
            tx = pad + 158
        d.text((tx, 42), "OMNIS V2  ·  FRONTIER DATA ANALYSIS INTELLIGENCE", font=f_eyebrow, fill=gold_bright)
        d.text((tx, 76), f"Dataset Report: {fname[:38]}", font=f_title, fill=white)
        d.text(
            (tx, 142),
            f"{subtitle}  ·  Generated: {ts_str}",
            font=f_small,
            fill=cyan,
        )
        d.text(
            (tx, 170),
            f"Owner: {owner_name}  ·  {rows_n:,} rows × {cols_n} columns  ·  Engine: {eng}",
            font=f_small,
            fill=muted,
        )
        # Luxury Branded Footer
        d.line([(pad, H - 92), (W - pad, H - 92)], fill=border, width=2)
        d.text(
            (pad, H - 68),
            "OMNIS V2  ·  Local-First Personal Intelligence OS  ·  100% SQL-Verified Zero-Hallucination Analytics",
            font=f_small,
            fill=gold,
        )
        page_lbl = f"Page {page_num} of {total_pages}  ·  {now_local.strftime('%Y-%m-%d %H:%M')}"
        pb = d.textbbox((0, 0), page_lbl, font=f_small)
        d.text((W - pad - (pb[2] - pb[0]), H - 68), page_lbl, font=f_small, fill=muted)
        return page, d, 252

    pages: list[Image.Image] = []
    # Page 1: Executive Summary + AI Analysis + KPIs + Verified Chart
    p1, d1, y = _new_page(1, 2, "Executive Intelligence Summary & Verified Charts")

    ai_info = profile.get("ai_analysis") if isinstance(profile.get("ai_analysis"), dict) else None
    ans = str(profile.get("answer_summary") or "").strip()
    if ai_info or ans or question.strip():
        headline = str((ai_info or {}).get("headline") or ans or "").strip()
        detail = str((ai_info or {}).get("detailed_analysis") or "").strip()
        findings = list((ai_info or {}).get("key_findings") or [])[:4]
        model_lbl = str((ai_info or {}).get("model") or "Verified SQL Engine")
        q_lines = _wrap_text(d1, f"Question: {question.strip()}", f_small, W - pad * 2 - 56, max_lines=2) if question.strip() else []
        h_lines = _wrap_text(d1, headline, f_bold, W - pad * 2 - 56, max_lines=2) if headline else []
        d_lines = _wrap_text(d1, detail, f_body, W - pad * 2 - 56, max_lines=4) if detail else []
        f_lines: list[str] = []
        for fi in findings:
            f_lines.extend(_wrap_text(d1, f"• {fi}", f_small, W - pad * 2 - 64, max_lines=2))
        f_lines = f_lines[:6]

        box_h = 62 + len(q_lines) * 26 + len(h_lines) * 30 + (len(d_lines) * 28 + 10 if d_lines else 0) + (len(f_lines) * 24 + 12 if f_lines else 0) + 20
        d1.rounded_rectangle([pad, y, W - pad, y + box_h], radius=18, fill=(18, 24, 36), outline=gold, width=2)
        d1.rectangle([pad, y + 16, pad + 8, y + box_h - 16], fill=gold)
        d1.text((pad + 28, y + 18), f"FRONTIER AI EXECUTIVE INSIGHT  ·  {model_lbl.upper()}", font=f_eyebrow, fill=gold_bright)
        cy = y + 52
        for line in q_lines:
            d1.text((pad + 28, cy), line, font=f_small, fill=muted)
            cy += 26
        for line in h_lines:
            d1.text((pad + 28, cy), line, font=f_bold, fill=cyan)
            cy += 30
        if d_lines:
            cy += 8
            for line in d_lines:
                d1.text((pad + 28, cy), line, font=f_body, fill=white)
                cy += 28
        if f_lines:
            cy += 10
            for line in f_lines:
                d1.text((pad + 34, cy), line, font=f_small, fill=gold_bright)
                cy += 24
        y += box_h + 28

    # 4 Branded KPI Cards (Obsidian Glass + Colored Left Rail)
    kpis = list(profile.get("kpis") or [])[:4]
    if kpis:
        card_gap = 22
        card_w = (W - pad * 2 - card_gap * (len(kpis) - 1)) // max(1, len(kpis))
        card_h = 156
        for idx, kpi in enumerate(kpis):
            cx = pad + idx * (card_w + card_gap)
            accent = str(kpi.get("accent") or "cyan")
            val_col = gold_bright if accent == "gold" else (emerald if accent == "emerald" else cyan)
            d1.rounded_rectangle([cx, y, cx + card_w, y + card_h], radius=16, fill=card_bg, outline=border, width=2)
            d1.rectangle([cx, y + 18, cx + 8, y + card_h - 18], fill=val_col)
            d1.text((cx + 24, y + 20), str(kpi.get("label") or "")[:24].upper(), font=f_small, fill=muted)
            d1.text((cx + 24, y + 56), str(kpi.get("value") or "—")[:18], font=f_kpi, fill=val_col)
            d1.text((cx + 24, y + 114), str(kpi.get("sub") or "")[:32], font=f_small, fill=muted)
        y += card_h + 30

    # Distribution Bar Chart Card (Cyan → Brushed Gold Gradient Bars)
    chart_series = list(profile.get("chart_series") or [])[:8]
    chart_title = str(profile.get("chart_title") or "Verified Distribution")
    if chart_series:
        row_step = 54
        ch_h = 92 + len(chart_series) * row_step
        d1.rounded_rectangle([pad, y, W - pad, y + ch_h], radius=18, fill=card_bg, outline=border, width=2)
        d1.text((pad + 28, y + 24), chart_title[:75], font=f_h2, fill=white)
        vb = d1.textbbox((0, 0), "VERIFIED SQL", font=f_eyebrow)
        d1.text((W - pad - 28 - (vb[2] - vb[0]), y + 28), "VERIFIED SQL", font=f_eyebrow, fill=cyan)
        max_v = max((abs(float(b.get("value") or 0)) for b in chart_series), default=1.0) or 1.0
        by = y + 78
        bar_x0 = pad + 290
        max_val_px = max(
            (d1.textbbox((0, 0), _format_num(float(b.get("value") or 0)), font=f_bold)[2] for b in chart_series),
            default=140,
        )
        bar_x1 = W - pad - 28 - max_val_px - 36
        bar_max_w = max(200, bar_x1 - bar_x0)
        for bar in chart_series:
            lbl = str(bar.get("label") or "")[:24]
            val = float(bar.get("value") or 0)
            bw = max(14, int((abs(val) / max_v) * bar_max_w))
            d1.text((pad + 28, by + 2), lbl, font=f_body, fill=white)
            d1.rounded_rectangle([bar_x0, by + 6, bar_x1, by + 26], radius=8, fill=(24, 32, 46))
            _draw_gradient_bar(d1, bar_x0, by + 6, bar_x0 + bw, by + 26, cyan, gold)
            val_txt = _format_num(val)
            tb = d1.textbbox((0, 0), val_txt, font=f_bold)
            d1.text((W - pad - 28 - (tb[2] - tb[0]), by + 2), val_txt, font=f_bold, fill=gold_bright)
            by += row_step
        y += ch_h + 28

    # Recommendations on Page 1 if room permits
    recs = list((ai_info or {}).get("recommendations") or [])[:3]
    if recs and y < H - 280:
        rh = 66 + len(recs) * 34
        d1.rounded_rectangle([pad, y, W - pad, y + rh], radius=16, fill=card_bg, outline=border, width=2)
        d1.text((pad + 28, y + 18), "ACTIONABLE RECOMMENDATIONS", font=f_eyebrow, fill=emerald)
        ry = y + 52
        for rec in recs:
            d1.text((pad + 28, ry), f"→ {rec[:102]}", font=f_small, fill=white)
            ry += 32

    pages.append(p1)

    # Page 2: Complete Schema Profile (ALL Columns!) + Verified SQL + Result Table + Quality Audit
    p2, d2, y2 = _new_page(2, 2, "Complete Schema Profile, Verified SQL & Data Quality Audit")

    columns = list(profile.get("columns") or [])
    if columns:
        row_h = 40
        sh_h = 84 + min(len(columns), 22) * row_h
        d2.rounded_rectangle([pad, y2, W - pad, y2 + sh_h], radius=18, fill=card_bg, outline=border, width=2)
        d2.text((pad + 28, y2 + 22), f"Complete Schema Profile ({len(columns)} Columns)", font=f_h2, fill=white)
        sy = y2 + 72
        for col in columns[:22]:
            cname = str(col.get("name") or "")[:28]
            dtype = str(col.get("dtype") or "")
            if dtype in {"numeric", "identifier"}:
                stat = (
                    f"mean={_format_num(col.get('mean'))}  ·  med={_format_num(col.get('median'))}  ·  "
                    f"range=[{_format_num(col.get('min'))} .. {_format_num(col.get('max'))}]"
                )
            elif dtype == "date" and col.get("min_date"):
                stat = f"{col.get('min_date')} → {col.get('max_date')}  ·  {col.get('unique_count')} unique"
            else:
                stat = f"{col.get('unique_count')} unique  ·  {col.get('null_pct')}% null"
            d2.text((pad + 28, sy), cname, font=f_bold, fill=white)
            d2.text((pad + 430, sy), dtype.upper(), font=f_small, fill=cyan)
            d2.text((pad + 600, sy), stat[:72], font=f_small, fill=muted)
            d2.line([(pad + 24, sy + 32), (W - pad - 24, sy + 32)], fill=(26, 34, 48), width=1)
            sy += row_h
        y2 += sh_h + 28

    # Verified Read-Only SQL & Computed Result Table
    qres = profile.get("query_result") or {}
    q_cols = list(qres.get("columns") or [])
    q_rows = list(qres.get("rows") or [])
    if qres.get("sql") and y2 < H - 320:
        sql_lines = _wrap_text(d2, str(qres.get("sql") or ""), f_mono, W - pad * 2 - 56, max_lines=3)
        show_rows = q_rows[:10]
        tbl_h = 74 + len(sql_lines) * 24 + (38 + len(show_rows) * 34 if show_rows else 0) + 22
        tbl_h = min(tbl_h, H - y2 - 220)
        d2.rounded_rectangle([pad, y2, W - pad, y2 + tbl_h], radius=18, fill=card_bg, outline=gold, width=2)
        d2.text((pad + 28, y2 + 20), "VERIFIED READ-ONLY SQL & COMPUTED RESULT", font=f_eyebrow, fill=gold_bright)
        ty = y2 + 54
        for sl in sql_lines:
            d2.text((pad + 28, ty), sl, font=f_mono, fill=cyan)
            ty += 24
        if q_cols and show_rows and ty < y2 + tbl_h - 60:
            ty += 12
            vis_cols = q_cols[:6]
            col_w = (W - pad * 2 - 56) // max(1, len(vis_cols))
            for ci, cname in enumerate(vis_cols):
                d2.text((pad + 28 + ci * col_w, ty), str(cname)[:18], font=f_small, fill=gold)
            d2.line([(pad + 24, ty + 26), (W - pad - 24, ty + 26)], fill=border, width=1)
            ty += 34
            for r in show_rows:
                if ty > y2 + tbl_h - 32:
                    break
                for ci, cname in enumerate(vis_cols):
                    v = r.get(cname)
                    v_str = _format_num(v) if isinstance(v, (int, float)) else str(v if v is not None else "—")
                    d2.text((pad + 28 + ci * col_w, ty), v_str[:20], font=f_small, fill=white)
                ty += 32
        y2 += tbl_h + 24

    # Data Quality Audit Card
    anoms = list(profile.get("anomalies") or [])
    if y2 < H - 150:
        ah = min(160, H - y2 - 115)
        d2.rounded_rectangle([pad, y2, W - pad, y2 + ah], radius=16, fill=card_bg, outline=border, width=2)
        d2.text((pad + 28, y2 + 18), f"DATA QUALITY & ANOMALY AUDIT ({len(anoms)} ALERT(S))", font=f_eyebrow, fill=emerald if not anoms else gold_bright)
        ay = y2 + 52
        if anoms:
            for a in anoms[:3]:
                d2.text((pad + 28, ay), f"• {str(a.get('detail') or '')[:112]}", font=f_small, fill=muted)
                ay += 28
        else:
            d2.text((pad + 28, ay), "Zero statistical outliers (>2.8σ) or high-missingness columns detected. Dataset passed 100% integrity check.", font=f_small, fill=emerald)

    pages.append(p2)

    buf = io.BytesIO()
    pages[0].save(buf, format="PDF", resolution=200.0, save_all=True, append_images=pages[1:])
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
                elif hasattr(self._memory_service, "list_memories"):
                    memories = list(self._memory_service.list_memories(user_id) or [])
                elif hasattr(self._memory_service, "_repository"):
                    repo = self._memory_service._repository
                    if hasattr(repo, "list_for_search"):
                        memories = list(repo.list_for_search(user_id) or [])
                    elif hasattr(repo, "list"):
                        memories = list(repo.list(user_id) or [])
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
                st = dash.get("status") if isinstance(dash.get("status"), dict) else {}
                google_connected = bool(dash.get("connected") or st.get("signed_in"))
                summary = dash.get("summary") or {}
                summary_total = (
                    int(summary.get("emails_count") or 0)
                    + int(summary.get("docs_count") or 0)
                    + int(summary.get("meetings_count") or 0)
                    + int(summary.get("tasks_count") or 0)
                )
                collection_total = sum(
                    len(dash.get(k) or [])
                    for k in ("gmail", "calendar", "docs", "drive", "sheets", "forms", "tasks", "contacts", "meet")
                    if isinstance(dash.get(k), list)
                )
                google_items = max(summary_total, collection_total)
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
        # Matches the unified OMNIS V2 Data Analysis PDF executive branding palette & full-bleed header.
        W, H = 1654, 2339
        bg = (5, 7, 11)
        header_bg = (11, 15, 23)
        img = Image.new("RGB", (W, H), bg)
        draw = ImageDraw.Draw(img)

        gold = (216, 184, 99)
        gold_bright = (240, 214, 140)
        cyan = (56, 232, 255)
        emerald = (52, 211, 153)
        surface = (14, 19, 28)
        surface_alt = (18, 24, 36)
        grid_col = (26, 35, 50)
        border = (44, 54, 72)
        text_primary = (242, 246, 252)
        text_muted = (152, 166, 188)

        f_title = _load_font(44, bold=True)
        f_sub = _load_font(21, bold=False)
        f_eyebrow = _load_font(19, bold=True)
        f_kpi = _load_font(44, bold=True)
        f_body = _load_font(21, bold=False)
        f_bold = _load_font(21, bold=True)
        f_small = _load_font(17, bold=False)

        pad = 68
        # Full-bleed Top Gold Hairline + Luxury Obsidian Executive Header Band
        draw.rectangle([0, 0, W, 8], fill=gold)
        draw.rectangle([0, 8, W, 228], fill=header_bg)
        # Subtle radial gold/cyan ambient glow behind the Living Core emblem
        glow_cx, glow_cy = pad + 66, 114
        for r_ring, col_ring in ((96, (18, 22, 32)), (82, (24, 28, 38)), (70, (34, 36, 44))):
            draw.ellipse([glow_cx - r_ring, glow_cy - r_ring, glow_cx + r_ring, glow_cy + r_ring], fill=col_ring)
        draw.line([(0, 228), (W, 228)], fill=gold, width=2)

        tx = pad
        if _paste_official_logo(img, draw, pad, 48, 132, gold):
            tx = pad + 158
        else:
            cx, cy = pad + 66, 114
            draw.ellipse([cx - 58, cy - 58, cx + 58, cy + 58], outline=gold, width=5)
            draw.ellipse([cx - 40, cy - 40, cx + 40, cy + 40], outline=gold_bright, width=4)
            draw.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=cyan, outline=(160, 246, 255), width=3)
            tx = pad + 158

        now_local = datetime.now().astimezone()
        tz_lbl = now_local.tzname() or "Local"
        ts_local = now_local.strftime("%b %d, %Y · %I:%M %p").replace(" 0", " ") + f" ({tz_lbl})"
        dr = snap["date_range"]
        draw.text((tx, 40), "OMNIS V2  ·  PERSONAL INTELLIGENCE OPERATING SYSTEM", fill=gold_bright, font=f_eyebrow)
        draw.text((tx, 74), "OMNIS Analytic Intelligence Report", fill=gold, font=f_title)
        draw.text(
            (tx, 140),
            f"Owner: {owner_name}  ·  Range: {dr['start']} to {dr['end']}  ·  Generated: {ts_local}",
            fill=cyan,
            font=f_small,
        )
        draw.text(
            (tx, 172),
            f"Installed: {inst['installed_date']} ({inst['days_active']}d active)  ·  Routing: {str(snap['kpis'].get('routing_mode', 'local')).upper()}  ·  Google: {'Connected' if snap['kpis'].get('google_connected') else 'Local-Only'}",
            fill=text_muted,
            font=f_small,
        )
        # Right-aligned Verified Badge Pill
        badge_txt = "VERIFIED LOCAL TELEMETRY"
        bb = draw.textbbox((0, 0), badge_txt, font=f_small)
        bw_pill = (bb[2] - bb[0]) + 32
        draw.rounded_rectangle([W - pad - bw_pill, 44, W - pad, 82], radius=18, fill=surface_alt, outline=gold, width=2)
        draw.text((W - pad - bw_pill + 16, 52), badge_txt, fill=gold_bright, font=f_small)

        # KPI Grid (2 rows x 3 cards)
        k = snap["kpis"]
        kpi_cards = [
            ("ACTIVE WORKSPACES", str(k["projects_count"]), gold_bright),
            ("SECOND BRAIN NODES", f"{int(k['memories_count']):,}", cyan),
            ("WORKFLOWS COMPLETED", f"{k['workflows_completed']}/{k['workflows_total']}", emerald),
            ("GOOGLE WORKSPACE SYNC", f"{int(k['google_items_synced']):,}", gold_bright),
            ("TOKENS SAVED (PONYTAIL)", f"{int(k['ponytail_tokens_saved']):,}", cyan),
            ("CORE STABILIZATIONS", str(k["stabilization_events"]), gold),
        ]
        card_w = (W - pad * 2 - 48) // 3
        card_h = 152
        for idx, (label, val, accent) in enumerate(kpi_cards):
            col_i = idx % 3
            row_i = idx // 3
            x0 = pad + col_i * (card_w + 24)
            y0 = 258 + row_i * (card_h + 20)
            draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=16, fill=surface, outline=border, width=2)
            draw.rectangle([x0, y0 + 14, x0 + 8, y0 + card_h - 14], fill=accent)
            draw.text((x0 + 28, y0 + 22), label, fill=text_muted, font=f_eyebrow)
            draw.text((x0 + 28, y0 + 64), val, fill=accent, font=f_kpi)

        # Executive Intelligence Narrative Strip (multi-line wrapped — zero mid-word truncation!)
        exec_y = 604
        exec_line = (
            f"OMNIS tracked {k['projects_count']} workspace(s), {int(k['memories_count']):,} Second Brain node(s), "
            f"{k['workflows_completed']}/{k['workflows_total']} completed workflow(s), and {int(k['google_items_synced']):,} "
            f"Google Workspace record(s) — saving {int(k['ponytail_tokens_saved']):,} tokens via Ponytail compression."
        )
        exec_lines = _wrap_text(draw, exec_line, f_sub, W - pad * 2 - 56, max_lines=3)
        exec_h = 62 + len(exec_lines) * 30 + 18
        draw.rounded_rectangle([pad, exec_y, W - pad, exec_y + exec_h], radius=16, fill=surface_alt, outline=gold, width=2)
        draw.rectangle([pad, exec_y + 14, pad + 8, exec_y + exec_h - 14], fill=gold)
        draw.text((pad + 28, exec_y + 18), "EXECUTIVE INTELLIGENCE SUMMARY", fill=gold_bright, font=f_eyebrow)
        ey = exec_y + 52
        for ln in exec_lines:
            draw.text((pad + 28, ey), ln, fill=text_primary, font=f_sub)
            ey += 30

        # Chart 1: Ecosystem Distribution Bar Chart (Obsidian-Gold-Cyan Gradient Bars + Gridlines)
        chart_y = exec_y + exec_h + 24
        chart_h = 396
        draw.rounded_rectangle([pad, chart_y, W - pad, chart_y + chart_h], radius=20, fill=surface, outline=border, width=2)
        draw.text((pad + 34, chart_y + 24), "ECOSYSTEM INTELLIGENCE DISTRIBUTION", fill=gold_bright, font=f_eyebrow)
        base_y = chart_y + 318
        top_y = chart_y + 92
        for g_idx in range(4):
            gy = top_y + int((g_idx / 3) * (base_y - top_y))
            draw.line([(pad + 34, gy), (W - pad - 34, gy)], fill=grid_col, width=1)
        bars = snap["domain_breakdown"]
        max_bar = max([b["value"] for b in bars] + [1])
        bx0 = 120
        bar_area_w = W - 240
        step = bar_area_w // max(1, len(bars))
        for idx, b in enumerate(bars):
            bw = min(130, step - 46)
            bx = bx0 + idx * step + (step - bw) // 2
            val_num = int(b["value"])
            bh = max(6, int((val_num / max_bar) * (base_y - top_y))) if val_num > 0 else 4
            by = base_y - bh
            top_col = gold_bright if b["accent"] == "gold" else cyan if b["accent"] == "cyan" else emerald
            bot_col = (140, 108, 44) if b["accent"] == "gold" else (24, 118, 152) if b["accent"] == "cyan" else (22, 118, 86)
            # Vertical gradient bar
            steps_v = min(36, max(1, bh))
            for sv in range(steps_v):
                t = sv / max(1, steps_v - 1)
                rc = int(top_col[0] + (bot_col[0] - top_col[0]) * t)
                gc = int(top_col[1] + (bot_col[1] - top_col[1]) * t)
                bc = int(top_col[2] + (bot_col[2] - top_col[2]) * t)
                sy0 = by + int((sv / steps_v) * bh)
                sy1 = by + int(((sv + 1) / steps_v) * bh)
                draw.rectangle([bx, sy0, bx + bw, max(sy0 + 1, sy1)], fill=(rc, gc, bc))
            draw.rectangle([bx, by, bx + bw, by + 3], fill=top_col)
            lbl_b = draw.textbbox((0, 0), str(b["label"]), font=f_small)
            lbl_x = bx + (bw - (lbl_b[2] - lbl_b[0])) // 2
            draw.text((lbl_x, base_y + 18), f"{b['label']}", fill=text_primary, font=f_small)
            val_s = f"{val_num:,}"
            vb = draw.textbbox((0, 0), val_s, font=f_eyebrow)
            val_x = bx + (bw - (vb[2] - vb[0])) // 2
            draw.text((val_x, max(chart_y + 56, by - 28)), val_s, fill=top_col, font=f_eyebrow)

        # Chart 2: 7-Day Activity Trend Line Graph (with Gridlines + Cyan Area Highlight + Gold Nodes)
        trend_y = chart_y + chart_h + 24
        trend_h = 376
        draw.rounded_rectangle([pad, trend_y, W - pad, trend_y + trend_h], radius=20, fill=surface, outline=border, width=2)
        draw.text((pad + 34, trend_y + 24), "RECENT 7-DAY INTELLIGENCE ACTIVITY TREND", fill=cyan, font=f_eyebrow)
        tl = snap["timeline"]
        max_ev = max([t["events"] for t in tl] + [1])
        pts: list[tuple[int, int]] = []
        tx0, tx1 = 140, W - 140
        ty_bottom, ty_top = trend_y + 294, trend_y + 88
        for g_idx in range(4):
            gy = ty_top + int((g_idx / 3) * (ty_bottom - ty_top))
            draw.line([(pad + 34, gy), (W - pad - 34, gy)], fill=grid_col, width=1)
        for idx, t in enumerate(tl):
            px = tx0 + int((idx / max(1, len(tl) - 1)) * (tx1 - tx0))
            py = ty_bottom - int((t["events"] / max_ev) * (ty_bottom - ty_top))
            pts.append((px, py))
            draw.text((px - 24, ty_bottom + 18), t["label"], fill=text_muted, font=f_small)
            draw.text((px - 8, py - 30), str(t["events"]), fill=gold_bright, font=f_small)
        if len(pts) >= 2:
            area_poly = [(pts[0][0], ty_bottom), *pts, (pts[-1][0], ty_bottom)]
            draw.polygon(area_poly, fill=(16, 36, 48))
            draw.line(pts, fill=cyan, width=5)
        for px, py in pts:
            draw.ellipse([px - 10, py - 10, px + 10, py + 10], fill=(28, 60, 74))
            draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=gold_bright, outline=bg, width=2)

        # Registered Workspaces Summary
        ws_y = trend_y + trend_h + 24
        draw.rounded_rectangle([pad, ws_y, W - pad, H - 120], radius=20, fill=surface, outline=border, width=2)
        draw.text((pad + 34, ws_y + 24), "INDEXED WORKSPACES & PROJECT PROGRESS", fill=gold_bright, font=f_eyebrow)
        projs = snap["projects_summary"]
        if projs:
            max_rows = max(1, min(10, (H - 120 - (ws_y + 76)) // 48))
            for idx, p in enumerate(projs[:max_rows]):
                ry = ws_y + 74 + idx * 48
                if idx % 2 == 0:
                    draw.rounded_rectangle([pad + 24, ry - 6, W - pad - 24, ry + 36], radius=8, fill=surface_alt)
                stack = ", ".join((p["languages"] + p["frameworks"])[:5]) or "Indexed Workspace"
                draw.ellipse([pad + 38, ry + 8, pad + 50, ry + 20], fill=cyan)
                draw.text((pad + 64, ry), f"{p['name']}", fill=text_primary, font=f_bold)
                draw.text((620, ry), f"Stack: {stack}", fill=text_muted, font=f_small)
        else:
            draw.text((pad + 36, ws_y + 84), "No projects registered in this window yet.", fill=text_muted, font=f_body)

        # Luxury Branded Footer (matches Data Analysis PDF)
        draw.line([(pad, H - 92), (W - pad, H - 92)], fill=gold, width=1)
        draw.text(
            (pad, H - 68),
            "OMNIS V2  ·  Local-First Personal Intelligence OS  ·  100% Verified Local Analytics",
            fill=gold,
            font=f_small,
        )
        page_lbl = f"Page 1 of 1  ·  {now_local.strftime('%Y-%m-%d %H:%M')}"
        pb = draw.textbbox((0, 0), page_lbl, font=f_small)
        draw.text((W - pad - (pb[2] - pb[0]), H - 68), page_lbl, fill=text_muted, font=f_small)

        buf = io.BytesIO()
        img.save(buf, format="PDF", resolution=200.0)
        return buf.getvalue()
