import base64
import binascii
import io
import re
import zipfile
from pathlib import PurePath
from xml.etree import ElementTree

MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024
MAX_TOTAL_ATTACHMENT_BYTES = 40 * 1024 * 1024
MAX_EXTRACTED_CHARS = 50_000

_TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".csv", ".json", ".jsonl", ".xml", ".yaml",
    ".yml", ".toml", ".ini", ".cfg", ".log", ".py", ".pyi", ".js", ".jsx",
    ".ts", ".tsx", ".html", ".css", ".scss", ".sql", ".sh", ".ps1", ".bat",
    ".go", ".rs", ".java", ".kt", ".c", ".h", ".cpp", ".cs", ".rb", ".php",
    ".swift", ".dart", ".vue", ".svelte", ".dockerfile",
}
_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def extract_attachments(items: list[dict[str, str]]) -> tuple[list[dict[str, str]], int]:
    extracted: list[dict[str, str]] = []
    total_bytes = 0
    for item in items:
        name = PurePath(item["name"].replace("\\", "/")).name
        suffix = PurePath(name).suffix.casefold()
        try:
            content = base64.b64decode(item["content_base64"], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError(f"{name}: attachment data is not valid base64") from exc
        if not content:
            raise ValueError(f"{name}: attachment is empty")
        if len(content) > MAX_ATTACHMENT_BYTES:
            raise ValueError(f"{name}: attachment exceeds the 25 MB limit")
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_ATTACHMENT_BYTES:
            raise ValueError("Attachments exceed the 40 MB combined limit")

        if suffix in _TEXT_EXTENSIONS or name.casefold() == "dockerfile":
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise ValueError(f"{name}: text files must use UTF-8 encoding") from exc
            extracted.append({
                "name": name,
                "kind": "text",
                "text": text[:MAX_EXTRACTED_CHARS],
            })
        elif suffix == ".pdf":
            extracted.append({
                "name": name,
                "kind": "text",
                "text": _extract_pdf(name, content),
            })
        elif suffix == ".docx":
            extracted.append({
                "name": name,
                "kind": "text",
                "text": _extract_docx(name, content),
            })
        elif suffix == ".pptx":
            extracted.append({
                "name": name,
                "kind": "text",
                "text": _extract_pptx(name, content),
            })
        elif suffix == ".ppt":
            extracted.append({
                "name": name,
                "kind": "text",
                "text": _extract_ppt(name, content),
            })
        elif suffix == ".xlsx":
            extracted.append({
                "name": name,
                "kind": "text",
                "text": _extract_xlsx(name, content),
            })
        elif suffix in _IMAGE_TYPES:
            if not _matches_image_type(suffix, content):
                raise ValueError(f"{name}: file contents do not match the image type")
            extracted.append({
                "name": name,
                "kind": "image",
                "content_type": _IMAGE_TYPES[suffix],
                "image_base64": base64.b64encode(content).decode("ascii"),
            })
        else:
            raise ValueError(f"{name}: unsupported attachment type")
    return extracted, total_bytes


def _matches_image_type(suffix: str, content: bytes) -> bool:
    if suffix == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if suffix == ".webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    return False


MAX_PDF_PAGES = 150


def _extract_pdf(name: str, content: bytes) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content), strict=False)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001
                raise ValueError(f"{name}: password-protected PDFs are not supported") from exc
        total_pages = len(reader.pages)
        chunks: list[str] = []
        total_chars = 0
        for page in reader.pages[:MAX_PDF_PAGES]:
            try:
                piece = page.extract_text() or ""
            except Exception:  # noqa: BLE001
                piece = ""
            if piece:
                chunks.append(piece)
                total_chars += len(piece)
                if total_chars >= MAX_EXTRACTED_CHARS:
                    break
        text = "\n".join(chunks)
        if total_pages > MAX_PDF_PAGES and text.strip():
            text = f"[Showing first {MAX_PDF_PAGES} of {total_pages} pages from {name}]\n" + text
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"{name}: PDF text could not be extracted ({exc})") from exc
    if not text.strip():
        return (
            f"[PDF Attached: {name} ({total_pages} page(s)) — no selectable text layer was found "
            "(likely a scanned or image-based PDF). Ask the user for key text or attach a page screenshot for visual analysis.]"
        )
    return text[:MAX_EXTRACTED_CHARS]


def _extract_docx(name: str, content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > 20 * 1024 * 1024:
                raise ValueError(f"{name}: document contents exceed the size limit")
            root = ElementTree.fromstring(archive.read(info))
    except ValueError:
        raise
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise ValueError(f"{name}: Word document could not be read") from exc
    text = " ".join(
        node.text or ""
        for node in root.iter()
        if node.tag.rsplit("}", 1)[-1] == "t"
    )
    if not text.strip():
        raise ValueError(f"{name}: document contains no readable text")
    return re.sub(r"\s+", " ", text)[:MAX_EXTRACTED_CHARS]


def _extract_pptx(name: str, content: bytes) -> str:
    """Extract ordered slide text and speaker notes from PowerPoint (.pptx) OpenXML archives."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            slide_entries = [
                info
                for info in archive.infolist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", info.filename)
            ]
            if not slide_entries:
                raise ValueError(f"{name}: PowerPoint presentation contains no slides")

            def _slide_num(info: zipfile.ZipInfo) -> int:
                m = re.search(r"(\d+)\.xml$", info.filename)
                return int(m.group(1)) if m else 0

            slide_entries.sort(key=_slide_num)
            notes_map = {
                _slide_num(info): info
                for info in archive.infolist()
                if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", info.filename)
            }

            chunks: list[str] = []
            total_chars = 0
            for info in slide_entries[:200]:
                if info.file_size > 10 * 1024 * 1024:
                    continue
                snum = _slide_num(info)
                root = ElementTree.fromstring(archive.read(info))
                texts = [
                    (node.text or "").strip()
                    for node in root.iter()
                    if node.tag.rsplit("}", 1)[-1] == "t" and (node.text or "").strip()
                ]
                slide_body = " ".join(texts)
                notes_text = ""
                if snum in notes_map and notes_map[snum].file_size <= 5 * 1024 * 1024:
                    try:
                        nroot = ElementTree.fromstring(archive.read(notes_map[snum]))
                        ntexts = [
                            (node.text or "").strip()
                            for node in nroot.iter()
                            if node.tag.rsplit("}", 1)[-1] == "t" and (node.text or "").strip()
                        ]
                        notes_text = " ".join(ntexts)
                    except ElementTree.ParseError:
                        notes_text = ""
                if slide_body or notes_text:
                    entry = f"[Slide {snum}] {slide_body}".strip()
                    if notes_text:
                        entry += f"\nNotes: {notes_text}"
                    chunks.append(entry)
                    total_chars += len(entry)
                    if total_chars >= MAX_EXTRACTED_CHARS:
                        break
    except ValueError:
        raise
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise ValueError(f"{name}: PowerPoint (.pptx) file could not be read") from exc

    joined = "\n\n".join(chunks).strip()
    if not joined:
        return (
            f"[PowerPoint Attached: {name} — slides appear image-only with no selectable text. "
            "Include key requirements in the prompt or attach exported slide screenshots.]"
        )
    return joined[:MAX_EXTRACTED_CHARS]


def _extract_ppt(name: str, content: bytes) -> str:
    """Extract text from legacy binary .ppt files (or renamed .pptx archives)."""
    if content[:2] == b"PK":
        return _extract_pptx(name, content)
    # Legacy OLE2 PowerPoint stores slide text primarily as UTF-16LE runs or ASCII runs
    utf16_runs = re.findall(rb"(?:[\x20-\x7e]\x00){6,}", content)
    decoded: list[str] = []
    seen: set[str] = set()
    for run in utf16_runs:
        try:
            s = run.decode("utf-16le", errors="ignore").strip()
        except Exception:  # noqa: BLE001
            continue
        s = re.sub(r"\s+", " ", s)
        if len(s) >= 6 and s not in seen and not s.startswith(("PowerPoint", "Microsoft ", "Root Entry")):
            seen.add(s)
            decoded.append(s)
            if sum(len(x) for x in decoded) >= MAX_EXTRACTED_CHARS:
                break
    if not decoded:
        ascii_runs = re.findall(rb"[\x20-\x7e]{10,}", content)
        for run in ascii_runs:
            s = re.sub(r"\s+", " ", run.decode("ascii", errors="ignore").strip())
            if len(s) >= 10 and s not in seen:
                seen.add(s)
                decoded.append(s)
                if sum(len(x) for x in decoded) >= MAX_EXTRACTED_CHARS:
                    break
    text = "\n".join(decoded).strip()
    if not text:
        return (
            f"[PowerPoint Attached: {name} (legacy .ppt) — no readable text extracted. "
            "Save as .pptx or PDF for full slide extraction.]"
        )
    return text[:MAX_EXTRACTED_CHARS]


def _extract_xlsx(name: str, content: bytes) -> str:
    """Extract cell text from Excel (.xlsx) workbooks via stdlib zipfile + XML."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            shared: list[str] = []
            if "xl/sharedStrings.xml" in archive.namelist():
                ss_root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
                for si in ss_root.iter():
                    if si.tag.rsplit("}", 1)[-1] == "si":
                        val = "".join(
                            (t.text or "")
                            for t in si.iter()
                            if t.tag.rsplit("}", 1)[-1] == "t"
                        ).strip()
                        shared.append(val)
            sheets = sorted(
                info.filename
                for info in archive.infolist()
                if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", info.filename)
            )
            chunks: list[str] = []
            total_chars = 0
            for idx, sname in enumerate(sheets[:20], start=1):
                root = ElementTree.fromstring(archive.read(sname))
                rows_out: list[str] = []
                for row in root.iter():
                    if row.tag.rsplit("}", 1)[-1] != "row":
                        continue
                    vals: list[str] = []
                    for cell in row:
                        if cell.tag.rsplit("}", 1)[-1] != "c":
                            continue
                        ctype = cell.attrib.get("t", "")
                        vnode = next((ch for ch in cell if ch.tag.rsplit("}", 1)[-1] == "v"), None)
                        if vnode is None or vnode.text is None:
                            continue
                        raw_v = vnode.text.strip()
                        if ctype == "s" and raw_v.isdigit() and int(raw_v) < len(shared):
                            vals.append(shared[int(raw_v)])
                        else:
                            vals.append(raw_v)
                    if vals:
                        rows_out.append(" | ".join(vals))
                    if len(rows_out) >= 200:
                        break
                if rows_out:
                    block = f"[Sheet {idx}]\n" + "\n".join(rows_out)
                    chunks.append(block)
                    total_chars += len(block)
                    if total_chars >= MAX_EXTRACTED_CHARS:
                        break
    except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise ValueError(f"{name}: Excel (.xlsx) file could not be read") from exc
    joined = "\n\n".join(chunks).strip()
    if not joined:
        raise ValueError(f"{name}: Excel workbook contains no readable cells")
    return joined[:MAX_EXTRACTED_CHARS]
