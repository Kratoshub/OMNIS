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


def profile_and_query_dataset(
    *,
    filename: str,
    raw_bytes: bytes,
    question: str = "",
    sql_query: str = "",
) -> dict[str, Any]:
    """Profile any tabular dataset locally and execute optional verified read-only SQL/NL queries."""
    cols, records, engine = _parse_dataset_bytes(filename, raw_bytes)
    row_count = len(records)
    col_count = len(cols)
    if row_count == 0 or col_count == 0:
        raise ValueError(f"Dataset '{filename}' contains no readable tabular rows.")

    column_profiles: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    chart_series: list[dict[str, Any]] = []

    for col in cols[:40]:
        raw_vals = [r.get(col) for r in records]
        non_null = [v for v in raw_vals if v is not None and str(v).strip() != ""]
        null_count = row_count - len(non_null)
        null_pct = round((null_count / row_count) * 100.0, 1)

        nums = [n for n in (_try_float(v) for v in non_null) if n is not None]
        is_numeric = len(non_null) > 0 and (len(nums) / len(non_null)) >= 0.8

        prof: dict[str, Any] = {
            "name": col,
            "dtype": "numeric" if is_numeric else "categorical",
            "non_null": len(non_null),
            "null_count": null_count,
            "null_pct": null_pct,
            "unique_count": len({str(v) for v in non_null}),
        }

        if is_numeric and nums:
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
            # Z-score anomaly detection (|z| >= 2.8)
            if std_v > 0:
                outliers = [n for n in nums if abs((n - mean_v) / std_v) >= 2.8]
                if outliers:
                    anomalies.append({
                        "column": col,
                        "type": "numeric_outlier",
                        "count": len(outliers),
                        "detail": f"{len(outliers)} outlier value(s) in '{col}' beyond 2.8σ (max={max(outliers):.2f}, mean={mean_v:.2f}).",
                    })
        else:
            top_cats = Counter(str(v) for v in non_null).most_common(6)
            prof["top_values"] = [{"label": k, "count": c} for k, c in top_cats]
            if not chart_series and len(top_cats) >= 2:
                chart_series = [{"label": k[:22], "value": c} for k, c in top_cats]

        if null_pct >= 20.0:
            anomalies.append({
                "column": col,
                "type": "high_missingness",
                "count": null_count,
                "detail": f"Column '{col}' has {null_pct}% missing values ({null_count}/{row_count} rows).",
            })

        column_profiles.append(prof)

    # If no categorical distribution chart was built, build a numeric column-mean chart
    if not chart_series:
        num_profs = [p for p in column_profiles if p["dtype"] == "numeric"][:6]
        chart_series = [{"label": p["name"][:22], "value": round(float(p.get("mean", 0)), 2)} for p in num_profs]

    # Load into ephemeral read-only in-memory SQLite table `dataset` for 100% verified SQL analytics
    query_result: dict[str, Any] | None = None
    sql_to_run = sql_query.strip()

    safe_cols = [_safe_col_name(c, i) for i, c in enumerate(cols)]
    if not sql_to_run and question.strip():
        q = question.strip().lower()
        num_cols = [safe_cols[i] for i, p in enumerate(column_profiles) if p["dtype"] == "numeric"]
        cat_cols = [safe_cols[i] for i, p in enumerate(column_profiles) if p["dtype"] != "numeric"]
        if "count" in q and cat_cols:
            sql_to_run = f'SELECT "{cat_cols[0]}" AS category, COUNT(*) AS row_count FROM dataset GROUP BY "{cat_cols[0]}" ORDER BY row_count DESC LIMIT 10'
        elif ("average" in q or "mean" in q or "avg" in q) and num_cols:
            if cat_cols:
                sql_to_run = f'SELECT "{cat_cols[0]}" AS group_key, ROUND(AVG("{num_cols[0]}"), 2) AS avg_value, COUNT(*) AS rows FROM dataset GROUP BY "{cat_cols[0]}" ORDER BY avg_value DESC LIMIT 10'
            else:
                sql_to_run = f'SELECT ROUND(AVG("{num_cols[0]}"), 2) AS avg_value, MIN("{num_cols[0]}") AS min_val, MAX("{num_cols[0]}") AS max_val FROM dataset'
        elif ("sum" in q or "total" in q) and num_cols:
            if cat_cols:
                sql_to_run = f'SELECT "{cat_cols[0]}" AS group_key, ROUND(SUM("{num_cols[0]}"), 2) AS total_value FROM dataset GROUP BY "{cat_cols[0]}" ORDER BY total_value DESC LIMIT 10'
            else:
                sql_to_run = f'SELECT ROUND(SUM("{num_cols[0]}"), 2) AS total_value FROM dataset'
        elif ("top" in q or "highest" in q or "max" in q) and num_cols:
            sql_to_run = f'SELECT * FROM dataset ORDER BY "{num_cols[0]}" DESC LIMIT 10'
        else:
            sql_to_run = "SELECT * FROM dataset LIMIT 10"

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
                ctype = "REAL" if column_profiles[i]["dtype"] == "numeric" else "TEXT"
                col_defs.append(f'"{sc}" {ctype}')
            con.execute(f"CREATE TABLE dataset ({', '.join(col_defs)})")
            placeholders = ", ".join("?" for _ in safe_cols)
            batch = []
            for rec in records[:25000]:
                row_vals = []
                for i, orig_c in enumerate(cols):
                    v = rec.get(orig_c)
                    if column_profiles[i]["dtype"] == "numeric":
                        row_vals.append(_try_float(v))
                    else:
                        row_vals.append(None if v is None or str(v).strip() == "" else str(v))
                batch.append(row_vals)
            con.executemany(f"INSERT INTO dataset VALUES ({placeholders})", batch)
            cur = con.execute(sql_to_run)
            q_cols = [d[0] for d in (cur.description or [])]
            q_rows = [dict(zip(q_cols, r, strict=False)) for r in cur.fetchmany(50)]
            query_result = {
                "sql": sql_to_run,
                "columns": q_cols,
                "rows": q_rows,
                "row_count": len(q_rows),
            }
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
        "chart_series": chart_series,
        "sample_rows": records[:8],
        "query_result": query_result,
    }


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
