from unittest.mock import Mock, patch

import pytest

from app.infrastructure.ollama import OllamaModelProvider


def test_batch_embedding_sends_all_inputs_and_preserves_vector_order():
    response = Mock()
    response.json.return_value = {"embeddings": [[1, 2], [3, 4]]}
    client = Mock()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    client.post.return_value = response
    provider = OllamaModelProvider("http://localhost:11434")

    with patch("app.infrastructure.ollama.httpx.Client", return_value=client):
        vectors = provider.embed_many_sync("embedding-model", ["first", "second"])

    assert vectors == [[1.0, 2.0], [3.0, 4.0]]
    client.post.assert_called_once_with(
        "http://localhost:11434/api/embed",
        json={"model": "embedding-model", "input": ["first", "second"]},
    )


def test_batch_embedding_rejects_misaligned_response():
    response = Mock()
    response.json.return_value = {"embeddings": [[1, 2]]}
    client = Mock()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    client.post.return_value = response
    provider = OllamaModelProvider("http://localhost:11434")

    with patch("app.infrastructure.ollama.httpx.Client", return_value=client), pytest.raises(
        RuntimeError, match="one embedding per input",
    ):
        provider.embed_many_sync("embedding-model", ["first", "second"])
