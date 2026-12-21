import json
import time
from collections.abc import AsyncIterator, Sequence

import httpx

from app.domain.ports import ModelRequest, ModelResponse


class OllamaModelProvider:
    def __init__(self, base_url: str, timeout_seconds: float = 60.0):
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    async def generate(self, request: ModelRequest) -> ModelResponse:
        payload = {
            "model": request.model,
            "prompt": request.prompt,
            "stream": False,
            "options": {"num_predict": request.max_output_tokens},
        }
        if request.system:
            payload["system"] = request.system
        if request.images:
            payload["images"] = list(request.images)
        timeout = httpx.Timeout(
            connect=min(self._timeout, 10.0),
            read=self._timeout,
            write=min(self._timeout, 15.0),
            pool=min(self._timeout, 10.0),
        )
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{self._base_url}/api/generate", json=payload)
            response.raise_for_status()
            data = response.json()
        text = data.get("response")
        if not isinstance(text, str):
            raise RuntimeError("Ollama response did not contain text")  # noqa: TRY004
        return ModelResponse(text=text, model=request.model)

    async def generate_stream(self, request: ModelRequest) -> AsyncIterator[str]:
        payload = {
            "model": request.model,
            "prompt": request.prompt,
            "stream": True,
            "options": {"num_predict": request.max_output_tokens},
        }
        if request.system:
            payload["system"] = request.system
        if request.images:
            payload["images"] = list(request.images)
        timeout = httpx.Timeout(
            connect=min(self._timeout, 10.0),
            read=self._timeout,
            write=min(self._timeout, 15.0),
            pool=min(self._timeout, 10.0),
        )
        async with httpx.AsyncClient(timeout=timeout) as client, client.stream(
            "POST", f"{self._base_url}/api/generate", json=payload,
        ) as response:
            response.raise_for_status()
            completed = False
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise RuntimeError("Ollama returned an invalid streaming event") from exc
                if not isinstance(data, dict):
                    raise TypeError("Ollama returned an invalid streaming event")
                token = data.get("response")
                if token is not None:
                    if not isinstance(token, str):
                        raise TypeError("Ollama stream contained a non-text response")
                    if token:
                        yield token
                if data.get("error"):
                    raise RuntimeError(f"Ollama streaming failed: {data['error']}")
                if data.get("done") is True:
                    completed = True
                    break
            if not completed:
                raise RuntimeError("Ollama stream ended before completion")

    async def available_models(self) -> set[str]:
        async with httpx.AsyncClient(timeout=min(self._timeout, 5.0)) as client:
            response = await client.get(f"{self._base_url}/api/tags")
            response.raise_for_status()
            data = response.json()
        models = data.get("models", [])
        return {
            item["name"] for item in models
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }

    async def inspect_model(self, model: str) -> tuple[bool, float | None, str | None]:
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=min(self._timeout, 5.0)) as client:
                response = await client.post(f"{self._base_url}/api/show", json={"name": model})
                response.raise_for_status()
            return True, (time.perf_counter() - started) * 1000, None
        except (OSError, TimeoutError, httpx.HTTPError, ValueError) as exc:
            return False, None, str(exc)

    async def embed(self, model: str, text: str) -> list[float]:
        safe_text = str(text or "")[:1500]
        async with httpx.AsyncClient(timeout=min(self._timeout, 10.0)) as client:
            response = await client.post(
                f"{self._base_url}/api/embed",
                json={"model": model, "input": safe_text},
            )
            response.raise_for_status()
            data = response.json()
        embeddings = data.get("embeddings")
        if (
            not isinstance(embeddings, list)
            or not embeddings
            or not isinstance(embeddings[0], list)
            or not all(isinstance(value, (int, float)) for value in embeddings[0])
        ):
            raise RuntimeError("Ollama response did not contain embeddings")
        return [float(value) for value in embeddings[0]]

    def embed_sync(self, model: str, text: str) -> list[float]:
        return self.embed_many_sync(model, [text])[0]

    def embed_many_sync(self, model: str, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        safe_texts = [str(t or "")[:1500] for t in texts]
        with httpx.Client(timeout=min(self._timeout, 10.0)) as client:
            response = client.post(
                f"{self._base_url}/api/embed",
                json={"model": model, "input": safe_texts},
            )
            response.raise_for_status()
            data = response.json()
        embeddings = data.get("embeddings")
        if (
            not isinstance(embeddings, list)
            or len(embeddings) != len(texts)
            or not all(
                isinstance(vector, list)
                and vector
                and all(isinstance(value, (int, float)) for value in vector)
                for vector in embeddings
            )
        ):
            raise RuntimeError("Ollama response did not contain one embedding per input")
        return [[float(value) for value in vector] for vector in embeddings]
