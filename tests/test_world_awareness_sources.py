from pathlib import Path
from types import SimpleNamespace

from app.infrastructure.sqlite import SQLiteDatabase
from app.world_awareness.service import SourceConnector, WorldAwarenessService


class PassingSourceAssessment:
    def __init__(self):
        self.claims = []

    def verify(self, claim, **kwargs):
        self.claims.append(claim)
        return SimpleNamespace(
            verification_result="verified",
            risk_level="low",
            confidence=0.98,
            model="test-model",
        )


def test_sync_assesses_each_unique_item_and_never_calls_single_source_verified(
    tmp_path: Path, monkeypatch,
):
    database = SQLiteDatabase(tmp_path / "world.db")
    database.initialize()
    connector_a = SourceConnector(
        "Publisher A", "https://publisher-a.example/feed", "technology",
    )
    connector_b = SourceConnector(
        "Publisher B", "https://publisher-b.example/feed", "technology",
    )
    entries = {
        connector_a.source: [{
            "title": "New processor announced!",
            "summary": "A new processor was announced.",
            "link": "https://news.example/story?utm_source=feed",
            "timestamp": "2026-11-05T00:00:00+00:00",
        }],
        connector_b.source: [{
            "title": "New processor announced",
            "summary": "Duplicate coverage of the same headline.",
            "link": "https://another.example/story",
            "timestamp": "2026-11-05T00:00:00+00:00",
        }],
    }
    monkeypatch.setattr(WorldAwarenessService, "CONNECTORS", (connector_a, connector_b))
    monkeypatch.setattr(
        WorldAwarenessService, "_fetch",
        staticmethod(lambda connector, timeout: entries[connector.source]),
    )
    verifier = PassingSourceAssessment()
    service = WorldAwarenessService(database, verifier)

    result = service.sync("user-1")

    assert result["items_added"] == 1
    assert len(verifier.claims) == 1
    assert result["items"][0]["verification_status"] == "source_reported"
    assert result["items"][0]["verification"]["independent_corroboration"] is False
    assert result["items"][0]["verification"]["source_policy"] == "configured_https_feed"
    assert result["items"][0]["verification"]["feed_host"] == "publisher-a.example"
    assert result["items"][0]["confidence"] <= 0.55
    persisted = database.list_world_items("user-1")
    assert persisted[0]["verification_status"] == "source_reported"

    repeated = service.sync("user-1")
    assert repeated["items_added"] == 0
    assert len(verifier.claims) == 1
    database.close()


def test_sync_rejects_non_https_story_links(tmp_path: Path, monkeypatch):
    database = SQLiteDatabase(tmp_path / "world-invalid-url.db")
    database.initialize()
    connector = SourceConnector(
        "Publisher", "https://publisher.example/feed", "technology",
    )
    monkeypatch.setattr(WorldAwarenessService, "CONNECTORS", (connector,))
    monkeypatch.setattr(
        WorldAwarenessService, "_fetch",
        staticmethod(lambda _connector, _timeout: [{
            "title": "Insecure story",
            "summary": "This story uses an insecure link.",
            "link": "http://publisher.example/story",
            "timestamp": "2026-11-05T00:00:00+00:00",
        }]),
    )
    verifier = PassingSourceAssessment()
    service = WorldAwarenessService(database, verifier)

    result = service.sync("user-1")

    assert result["items_added"] == 0
    assert result["errors"]
    assert not verifier.claims
    database.close()
