"""Regression tests for PPTX, PPT, and XLSX attachment extraction (Workflow Studio & Chat)."""
from __future__ import annotations

import base64
import io
import zipfile

from app.api.attachments import extract_attachments


def _make_sample_pptx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "ppt/slides/slide1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Inventra AI Roadmap</a:t></a:r></a:p>"
            "<a:p><a:r><a:t>Warehouse telemetry and inventory alerts</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>",
        )
        zf.writestr(
            "ppt/slides/slide2.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>KPI Dashboard</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>",
        )
        zf.writestr(
            "ppt/notesSlides/notesSlide1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Prioritize dark obsidian UI</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:notes>",
        )
    return buf.getvalue()


def test_extract_pptx_slides_and_notes() -> None:
    raw = _make_sample_pptx()
    items, total_bytes = extract_attachments(
        [{"name": "Product_Deck.pptx", "content_base64": base64.b64encode(raw).decode("ascii")}]
    )
    assert total_bytes == len(raw)
    assert len(items) == 1
    assert items[0]["kind"] == "text"
    txt = items[0]["text"]
    assert "[Slide 1]" in txt
    assert "Inventra AI Roadmap" in txt
    assert "Prioritize dark obsidian UI" in txt
    assert "[Slide 2]" in txt
    assert "KPI Dashboard" in txt


def test_extract_legacy_ppt_text() -> None:
    payload = b"\xd0\xcf\x11\xe0" + "OMNIS Architecture Deck".encode("utf-16le") + b"\x00\x00"
    items, _ = extract_attachments(
        [{"name": "Legacy_Deck.ppt", "content_base64": base64.b64encode(payload).decode("ascii")}]
    )
    assert len(items) == 1
    assert "OMNIS Architecture Deck" in items[0]["text"]
