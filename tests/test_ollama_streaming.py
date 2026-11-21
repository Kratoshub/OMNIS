import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.domain.ports import ModelRequest
from app.infrastructure.ollama import OllamaModelProvider


def test_ollama_provider_yields_tokens_before_generation_finishes():
    generation_finished = threading.Event()
    received_payload = {}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            received_payload.update(json.loads(self.rfile.read(length)))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for event in (
                {"response": "first "},
                {"response": "second"},
                {"done": True},
            ):
                encoded = (json.dumps(event) + "\n").encode()
                self.wfile.write(f"{len(encoded):X}\r\n".encode() + encoded + b"\r\n")
                self.wfile.flush()
                if event["response"] == "first ":
                    time.sleep(0.1)
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            generation_finished.set()

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    provider = OllamaModelProvider(f"http://127.0.0.1:{server.server_port}")
    first_token_before_completion = []

    async def collect():
        tokens = []
        async for token in provider.generate_stream(
            ModelRequest(prompt="prompt", model="test-model"),
        ):
            tokens.append(token)
            if len(tokens) == 1:
                first_token_before_completion.append(not generation_finished.is_set())
        return tokens

    try:
        tokens = asyncio.run(collect())
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert tokens == ["first ", "second"]
    assert first_token_before_completion == [True]
    assert received_payload["stream"] is True
    assert received_payload["model"] == "test-model"
    assert received_payload["options"]["num_predict"] == 4096


def test_ollama_provider_surfaces_stream_errors():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            body = b'{"error":"model unavailable"}\n'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    provider = OllamaModelProvider(f"http://127.0.0.1:{server.server_port}")

    async def collect():
        return [token async for token in provider.generate_stream(
            ModelRequest(prompt="prompt", model="test-model"),
        )]

    try:
        try:
            asyncio.run(collect())
        except RuntimeError as exc:
            assert "model unavailable" in str(exc)
        else:
            raise AssertionError("stream errors must be surfaced")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_ollama_provider_rejects_truncated_streams():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            body = b'{"response":"partial"}\n'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    provider = OllamaModelProvider(f"http://127.0.0.1:{server.server_port}")

    async def collect():
        return [token async for token in provider.generate_stream(
            ModelRequest(prompt="prompt", model="test-model"),
        )]

    try:
        try:
            asyncio.run(collect())
        except RuntimeError as exc:
            assert "ended before completion" in str(exc)
        else:
            raise AssertionError("truncated stream must be rejected")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_ollama_provider_lists_models_and_embeds():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/tags":
                body = b'{"models":[{"name":"llama3:8b"},{"name":"mistral:7b"}]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            length = int(self.headers["Content-Length"])
            payload = json.loads(self.rfile.read(length))
            if self.path == "/api/show":
                assert payload["name"] == "llama3:8b"
                body = b'{"status":"ok"}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/embed":
                assert payload["model"] == "llama3:8b"
                if payload["input"] == "hello":
                    body = b'{"embeddings":[[1.0, 2.0]]}'
                else:
                    assert payload["input"] == ["hello", "world"]
                    body = b'{"embeddings":[[1.0, 2.0],[3.0, 4.0]]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    provider = OllamaModelProvider(f"http://127.0.0.1:{server.server_port}")

    try:
        available = asyncio.run(provider.available_models())
        healthy, latency_ms, error = asyncio.run(provider.inspect_model("llama3:8b"))
        embedding = asyncio.run(provider.embed("llama3:8b", "hello"))
        batch = provider.embed_many_sync("llama3:8b", ["hello", "world"])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert available == {"llama3:8b", "mistral:7b"}
    assert healthy is True
    assert latency_ms is not None
    assert error is None
    assert embedding == [1.0, 2.0]
    assert batch == [[1.0, 2.0], [3.0, 4.0]]
