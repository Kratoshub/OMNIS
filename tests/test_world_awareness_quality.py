from types import SimpleNamespace

import pytest

from app.world_awareness.service import SourceConnector, WorldAwarenessService


class EmptyWorldContext:
    def world_context(self, user_id):
        return {"missions": [], "projects": [], "goals": []}


def test_world_item_is_not_labeled_verified_when_verification_has_risk():
    service = WorldAwarenessService(EmptyWorldContext(), verification_agent=None)
    report = SimpleNamespace(
        verification_result="verified_with_risk",
        risk_level="medium",
        confidence=0.8,
        model="test-model",
    )
    with pytest.raises(ValueError, match="did not pass verification"):
        service._build_item(
            SourceConnector("Trusted source", "https://example.test/feed", "technology"),
            {
                "title": "A reported development",
                "summary": "A source summary",
                "link": "https://example.test/story",
                "timestamp": "2026-11-05T00:00:00+00:00",
            },
            "user-1",
            report,
        )
