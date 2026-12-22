import base64
import io
import zipfile

import pytest

from app.api.attachments import extract_attachments


def _encoded(name: str, content: bytes) -> dict[str, str]:
    return {"name": name, "content_base64": base64.b64encode(content).decode("ascii")}


def _docx(text: str) -> bytes:
    output = io.BytesIO()
    xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return output.getvalue()


def _pdf(text: str) -> bytes:
    content = f"BT /F1 12 Tf 72 72 Td ({text}) Tj ET".encode("ascii")
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content + b"\nendstream"
        ),
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(bodies, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF".encode("ascii")
    )
    return bytes(output)


def test_extracts_text_code_word_pdf_and_image_attachments():
    image = b"\x89PNG\r\n\x1a\nimage"
    extracted, total = extract_attachments([
        _encoded(r"..\notes.txt", b"Release notes"),
        _encoded("Dockerfile", b"FROM python:3.14"),
        _encoded("brief.docx", _docx("Project brief")),
        _encoded("brief.pdf", _pdf("PDF summary")),
        _encoded("chart.png", image),
    ])

    assert [item["name"] for item in extracted] == [
        "notes.txt", "Dockerfile", "brief.docx", "brief.pdf", "chart.png",
    ]
    assert extracted[0]["text"] == "Release notes"
    assert extracted[1]["text"] == "FROM python:3.14"
    assert extracted[2]["text"] == "Project brief"
    assert extracted[3]["text"] == "PDF summary"
    assert extracted[4]["content_type"] == "image/png"
    assert base64.b64decode(extracted[4]["image_base64"]) == image
    assert total == sum(len(base64.b64decode(item["content_base64"])) for item in [
        _encoded("notes.txt", b"Release notes"),
        _encoded("Dockerfile", b"FROM python:3.14"),
        _encoded("brief.docx", _docx("Project brief")),
        _encoded("brief.pdf", _pdf("PDF summary")),
        _encoded("chart.png", image),
    ])


@pytest.mark.parametrize(
    ("name", "content", "error"),
    [
        ("bad.txt", b"\xff", "UTF-8"),
        ("bad.pdf", b"not a pdf", "PDF text"),
        ("bad.docx", b"not a docx", "Word document"),
        ("bad.exe", b"program", "unsupported"),
        ("bad.txt", b"", "empty"),
    ],
)
def test_rejects_unreadable_or_unsupported_attachments(name, content, error):
    with pytest.raises(ValueError, match=error):
        extract_attachments([_encoded(name, content)])


def test_rejects_invalid_base64_and_excessive_combined_size(monkeypatch):
    with pytest.raises(ValueError, match="valid base64"):
        extract_attachments([{"name": "notes.txt", "content_base64": "%%"}])

    monkeypatch.setattr("app.api.attachments.MAX_TOTAL_ATTACHMENT_BYTES", 3)
    with pytest.raises(ValueError, match="combined limit"):
        extract_attachments([
            _encoded("one.txt", b"ab"),
            _encoded("two.txt", b"cd"),
        ])


def test_rejects_attachment_above_individual_size_limit(monkeypatch):
    monkeypatch.setattr("app.api.attachments.MAX_ATTACHMENT_BYTES", 2)

    with pytest.raises(ValueError, match="25 MB limit"):
        extract_attachments([_encoded("notes.txt", b"abc")])


def test_rejects_image_with_mismatched_extension():
    with pytest.raises(ValueError, match="do not match"):
        extract_attachments([_encoded("chart.png", b"not an image")])
