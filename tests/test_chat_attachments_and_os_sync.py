import base64
import io
import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.domain.ports import ModelRequest, ModelResponse
from app.infrastructure.ollama import OllamaModelProvider
from app.main import app


def _encoded(name: str, content: bytes) -> dict[str, str]:
    return {"name": name, "content_base64": base64.b64encode(content).decode("ascii")}


def _make_docx(text: str) -> bytes:
    output = io.BytesIO()
    xml = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return output.getvalue()


def _make_pdf(text: str) -> bytes:
    content = f"BT /F1 12 Tf 40 72 Td ({text}) Tj ET".encode("ascii")
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 500 180] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
            + content
            + b"\nendstream"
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


def _install_grounded_fake_ollama(monkeypatch) -> list[str]:
    captured_prompts: list[str] = []

    async def fake_available_models(self) -> set[str]:
        return {
            "llama3.1:8b",
            "llama3:8b",
            "mistral:7b",
            "deepseek-r1:14b",
            "qwen2.5-coder:7b",
            "qwen2.5-coder:14b",
            "deepseek-coder:latest",
            "mxbai-embed-large",
        }

    def fake_reply(prompt: str, model: str) -> str:
        captured_prompts.append(prompt)
        lower = prompt.lower()
        # Verification Agent JSON contract (including <think> block resilience)
        if '"verdict"' in prompt and "supported|unsupported|uncertain" in prompt:
            return (
                "<think>Checking evidence alignment carefully.</think>\n"
                '{"verdict": "supported", "confidence": 0.94, "reason": "Supported by verified context."}'
            )
        if "siva daa manual" in lower or "dijkstra" in lower:
            return (
                "SIVA DAA MANUAL covers Design and Analysis of Algorithms, specifically "
                "Dijkstra shortest-path complexity O((V + E) log V) and dynamic programming."
            )
        if "quarterly architecture audit" in lower or "milestone alpha-9" in lower:
            return (
                "The attached document covers the Quarterly Architecture Audit and "
                "identifies Milestone Alpha-9 due on October 15 with zero-CDN offline UI goals."
            )
        if "google rolls out new search homepage" in lower or "ars technica" in lower:
            return (
                "Impact Analysis: Google's AI chat-first homepage reinforces your active mission "
                "'Launch OMNIS v1.0 Desktop Platform' and directly informs your 'SaaS Landing Page' "
                "workspace by validating conversational entry points."
            )
        if "saas landing page" in lower:
            return (
                "Your 'SaaS Landing Page' workspace is an HTML/CSS/JavaScript web application "
                "provisioned with the offline /omnis_ui design system and pricing calculator."
            )
        return "Grounded OMNIS response based on verified platform context."

    async def fake_generate(self, request: ModelRequest) -> ModelResponse:
        return ModelResponse(
            text=fake_reply(request.prompt, request.model),
            model=request.model,
        )

    async def fake_stream(self, request: ModelRequest):
        reply = fake_reply(request.prompt, request.model)
        for token in reply.split(" "):
            yield token + " "

    monkeypatch.setattr(OllamaModelProvider, "available_models", fake_available_models)
    monkeypatch.setattr(OllamaModelProvider, "generate", fake_generate)
    monkeypatch.setattr(OllamaModelProvider, "generate_stream", fake_stream)
    return captured_prompts


def test_pdf_and_docx_chat_analysis_works_across_single_and_followup_turns(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "chat_pdf.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    captured_prompts = _install_grounded_fake_ollama(monkeypatch)
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            conv = client.post("/conversations", json={"user_id": "local-user"}).json()
            conv_id = conv["id"]

            # Turn 1: Upload real PDF binary with short "analyse this" prompt
            pdf_bytes = _make_pdf("Quarterly Architecture Audit Milestone Alpha-9 October 15")
            resp1 = client.post(
                "/experience/requests",
                json={
                    "user_id": "local-user",
                    "conversation_id": conv_id,
                    "message": "analyse this",
                    "attachments": [_encoded("audit-report.pdf", pdf_bytes)],
                },
            )
            assert resp1.status_code == 200
            body1 = resp1.json()
            assert body1["status"] == "ANSWERED"
            assert "couldn't verify a reliable answer" not in body1["message"].lower()
            assert "Milestone Alpha-9" in body1["message"]
            assert any("Quarterly Architecture Audit" in p for p in captured_prompts)

            # Turn 2: Follow-up question in same conversation WITHOUT re-uploading the PDF
            captured_prompts.clear()
            resp2 = client.post(
                "/experience/requests",
                json={
                    "user_id": "local-user",
                    "conversation_id": conv_id,
                    "message": "What milestone deadline is mentioned in that PDF?",
                },
            )
            assert resp2.status_code == 200
            body2 = resp2.json()
            assert body2["status"] == "ANSWERED"
            assert "couldn't verify a reliable answer" not in body2["message"].lower()
            assert "October 15" in body2["message"]
            assert any("Quarterly Architecture Audit" in p for p in captured_prompts)

            # Turn 3: Streamed DOCX upload (reproducing SIVA DAA MANUAL.docx + "analyse this")
            conv2 = client.post("/conversations", json={"user_id": "local-user"}).json()
            docx_bytes = _make_docx(
                "SIVA DAA MANUAL: Dijkstra shortest path and dynamic programming lab exercises. " * 40
            )
            with client.stream(
                "POST",
                "/experience/stream",
                json={
                    "user_id": "local-user",
                    "conversation_id": conv2["id"],
                    "message": "analyse this",
                    "attachments": [_encoded("SIVA DAA MANUAL.docx", docx_bytes)],
                },
            ) as stream_resp:
                assert stream_resp.status_code == 200
                lines = [json.loads(line) for line in stream_resp.iter_lines() if line.strip()]

            status_events = [e for e in lines if e.get("event_type") == "status"]
            final_events = [e for e in lines if e.get("event_type") == "response"]
            assert len(final_events) == 1
            assert any(e.get("message") == "ANSWERED" for e in status_events)
            assert final_events[0]["data"]["truthfulness"]["truthfulness"] is True
            assert "couldn't verify a reliable answer" not in final_events[0]["message"].lower()
            assert "SIVA DAA MANUAL" in final_events[0]["message"]
    finally:
        get_settings.cache_clear()


def test_cross_os_analytical_prompt_and_named_project_queries_sync_with_presence_and_preserve_guardrails(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "os_sync.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    captured_prompts = _install_grounded_fake_ollama(monkeypatch)
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            # Seed an active mission + registered SaaS Landing Page workspace
            mission = client.post(
                "/missions",
                json={
                    "user_id": "local-user",
                    "title": "Launch OMNIS v1.0 Desktop Platform",
                    "purpose": "Ship offline-first AI OS with full chat and project sync",
                },
            ).json()
            assert mission["id"]

            saas_dir = tmp_path / "SaaS Landing Page"
            saas_dir.mkdir()
            (saas_dir / "index.html").write_text("<!doctype html><html><body>SaaS</body></html>", encoding="utf-8")
            (saas_dir / "architecture.json").write_text(
                json.dumps({
                    "domain": "saas_platform",
                    "ui_theme": "startup",
                    "key_requirements": ["Interactive pricing tier toggle", "Hero CTA"],
                }),
                encoding="utf-8",
            )
            proj = client.post(
                "/projects",
                json={
                    "user_id": "local-user",
                    "path": str(saas_dir),
                },
            ).json()
            assert proj["has_live_preview"] is True
            assert proj["live_preview_url"] == f"/system/projects/{proj['id']}/preview/index.html"

            # 1. Exact analytical prompt from screenshot must NOT return Project Attention Summary
            captured_prompts.clear()
            impact = client.post(
                "/experience/requests",
                json={
                    "user_id": "local-user",
                    "message": (
                        'Analyze how "Google rolls out new search homepage with AI chat history '
                        'and no search button" (Ars Technica) affects my active missions and projects.'
                    ),
                },
            ).json()
            assert impact["status"] == "ANSWERED"
            assert "Project Attention Summary" not in impact["message"]
            assert "Launch OMNIS v1.0 Desktop Platform" in impact["message"]
            assert any("Launch OMNIS v1.0 Desktop Platform" in p and "SaaS Landing Page" in p for p in captured_prompts)

            # 2. Asking about a project by name ("What do you know about SaaS Landing Page?")
            named = client.post(
                "/experience/requests",
                json={
                    "user_id": "local-user",
                    "message": "What do you know about SaaS Landing Page?",
                },
            ).json()
            assert named["status"] == "ANSWERED"
            assert "couldn't verify a reliable answer" not in named["message"].lower()
            assert "SaaS Landing Page" in named["message"]
            assert any("Interactive pricing tier toggle" in p for p in captured_prompts)

            # 3. Direct Presence operating state query ("What is happening right now?")
            presence_sync = client.post(
                "/experience/requests",
                json={
                    "user_id": "local-user",
                    "message": "What is happening right now?",
                },
            ).json()
            assert presence_sync["status"] == "ANSWERED"
            assert "Live OMNIS Operating State" in presence_sync["message"]
            assert "Launch OMNIS v1.0 Desktop Platform" in presence_sync["message"]
            assert "1 registered workspace(s) total" in presence_sync["message"]

            # 4. Truthfulness guardrail MUST still block ungrounded personal facts
            blocked = client.post(
                "/experience/requests",
                json={
                    "user_id": "local-user",
                    "message": "What is my salary?",
                },
            ).json()
            assert blocked["status"] == "INSUFFICIENT_EVIDENCE"
    finally:
        get_settings.cache_clear()


def test_consecutive_chat_builds_create_distinct_projects_and_sync_with_workflows_and_delete(
    tmp_path: Path, monkeypatch,
):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "chat_builds.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            # Build 1 from chat
            wf1 = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "local-user",
                    "objective": "Build a SaaS Landing Page",
                    "run_async": False,
                    "inject_self_healing_demo": False,
                },
            ).json()
            assert wf1["state"] == "COMPLETED"
            proj1_id = wf1["project_id"]
            assert wf1["project_name"]

            # Build 2 from chat while activeProjectId (proj1_id) is passed by the UI!
            wf2 = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "local-user",
                    "project_id": proj1_id,
                    "objective": "Build a Pomodoro Focus Timer",
                    "run_async": False,
                    "inject_self_healing_demo": False,
                },
            ).json()
            assert wf2["state"] == "COMPLETED"
            proj2_id = wf2["project_id"]
            assert proj2_id != proj1_id, "Second 'Build ...' must NOT overwrite the first project!"

            projects = client.get("/projects", params={"user_id": "local-user"}).json()
            assert len(projects) == 2
            assert all(p["has_live_preview"] is True for p in projects)

            workflows = client.get(
                "/system/workflows", params={"user_id": "local-user", "limit": 50},
            ).json()
            wf_project_ids = {w["project_id"] for w in workflows}
            assert {proj1_id, proj2_id}.issubset(wf_project_ids)
            assert all(w.get("project_name") for w in workflows)

            # Deleting proj1 removes both the project AND its linked workflow record
            del_resp = client.delete(f"/projects/{proj1_id}", params={"user_id": "local-user"})
            assert del_resp.status_code == 204

            remaining_projects = client.get("/projects", params={"user_id": "local-user"}).json()
            assert [p["id"] for p in remaining_projects] == [proj2_id]

            remaining_workflows = client.get(
                "/system/workflows", params={"user_id": "local-user", "limit": 50},
            ).json()
            assert proj1_id not in {w["project_id"] for w in remaining_workflows}
            assert proj2_id in {w["project_id"] for w in remaining_workflows}
    finally:
        get_settings.cache_clear()
