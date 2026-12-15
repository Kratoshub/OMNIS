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
            raise ValueError(f"{name}: attachment exceeds the 8 MB limit")
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_ATTACHMENT_BYTES:
            raise ValueError("Attachments exceed the 20 MB combined limit")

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
