from app.intelligence.strategic import StrategicIntelligenceService


class ContextDatabase:
    def world_context(self, user_id: str) -> dict[str, list[dict]]:
        return {
            "missions": [
                {"id": "m1", "title": "Build OMNIS", "purpose": "Create a local coding assistant"},
            ],
            "projects": [
                {"id": "p1", "name": "OMNIS", "root_path": "C:/OMINS"},
            ],
            "goals": [
                {"id": "g1", "mission_id": "m1", "title": "Improve verification", "description": "Verify coding responses"},
            ],
        }


def test_assessment_connects_information_to_explicit_mission_and_project_context() -> None:
    service = StrategicIntelligenceService(ContextDatabase())

    assessment = service.assess(
        user_id="user-1",
        kind="memory",
        title="OMNIS verification should inspect coding responses",
        content="Keep verification evidence visible.",
        source="user_note",
        confidence=0.9,
        importance=0.8,
        project_id="p1",
    )

    assert assessment["mission_impact"]["items"][0]["id"] == "m1"
    assert assessment["project_impact"]["items"][0]["id"] == "p1"
    assert assessment["repository_impact"]["items"][0]["path"] == "C:/OMINS"
    assert assessment["confidence"]["value"] == 0.9
    assert assessment["priority"]["score"] is not None
    assert assessment["evidence"][0]["source"] == "user_note"


def test_assessment_does_not_invent_unlinked_impacts_or_missing_confidence() -> None:
    service = StrategicIntelligenceService(ContextDatabase())

    assessment = service.assess(
        user_id="user-1",
        kind="memory",
        title="Gardening notes",
        content="Tomatoes grow well in warm weather.",
        source="user_note",
        confidence=None,
    )

    assert assessment["mission_impact"]["items"] == []
    assert assessment["project_impact"]["items"] == []
    assert assessment["mission_impact"]["assessment"].startswith("No direct")
    assert assessment["risk"]["level"] == "Not established"
    assert assessment["opportunity"]["level"] == "Not established"
    assert assessment["priority"]["level"] == "Unrated"
    assert assessment["priority"]["score"] is None
    assert assessment["confidence"]["value"] is None


def test_assessment_exposes_source_risk_and_opportunity_signals() -> None:
    service = StrategicIntelligenceService(ContextDatabase())

    assessment = service.assess(
        user_id="user-1",
        kind="repository_fact",
        title="Deprecated dependency vulnerability",
        content="Upgrade to improve support and reduce exposure.",
        source="repository_index",
        confidence=0.85,
        project_id="p1",
    )

    assert assessment["risk"]["level"] == "Elevated"
    assert "deprecated" in assessment["risk"]["assessment"]
    assert assessment["opportunity"]["level"] == "Signal"
    assert assessment["recommendation"]["action"] == "Review"


def test_world_event_preserves_verification_and_citation_context() -> None:
    service = StrategicIntelligenceService(ContextDatabase())

    assessment = service.assess_world_item("user-1", {
        "id": "event-1",
        "title": "Security vulnerability affects OMNIS",
        "summary": "A verified advisory describes an affected coding dependency.",
        "source": "Security advisory",
        "link": "https://example.test/advisory",
        "timestamp": "2026-11-04T00:00:00Z",
        "confidence": 0.92,
        "topic": "cybersecurity",
        "affected_projects": [{"id": "p1", "name": "OMNIS"}],
        "affected_repositories": ["C:/OMINS"],
        "risk_assessment": "Review the affected dependency.",
        "recommendation": "Review",
        "recommendation_reason": "Verified source identifies an exposure.",
    })

    assert assessment["confidence"]["value"] == 0.92
    assert assessment["evidence"][0]["url"] == "https://example.test/advisory"
    assert assessment["project_impact"]["items"][0]["name"] == "OMNIS"
    assert assessment["repository_impact"]["items"][0]["path"] == "C:/OMINS"
    assert assessment["recommendation"]["action"] == "Review"


def test_world_event_connects_explicit_technology_to_registered_project_stack() -> None:
    class StackDatabase(ContextDatabase):
        def world_context(self, user_id: str) -> dict[str, list[dict]]:
            context = super().world_context(user_id)
            context["projects"][0]["languages"] = ["Python"]
            context["projects"][0]["frameworks"] = ["FastAPI"]
            return context

    assessment = StrategicIntelligenceService(StackDatabase()).assess_world_item("user-1", {
        "id": "event-2",
        "title": "FastAPI adds support for Python deployments",
        "summary": "The release introduces new capabilities.",
        "source": "Engineering publication",
        "link": "https://example.test/fastapi",
        "timestamp": "2026-11-04T00:00:00Z",
        "confidence": 0.9,
        "topic": "technology",
    })

    assert assessment["technology_relevance"]["level"] == "Relevant"
    assert {match["technology"] for match in assessment["technology_relevance"]["matches"]} == {
        "Python", "FastAPI",
    }
    assert assessment["project_impact"]["items"][0]["name"] == "OMNIS"
    assert "project(s): OMNIS" in assessment["why_this_matters"]
    assert assessment["potential_impact"]["score"] == 0.2
    assert assessment["recommendation"]["action"] in {"Monitor", "Assess impact"}


def test_world_event_does_not_claim_a_technology_stack_match_without_evidence() -> None:
    assessment = StrategicIntelligenceService(ContextDatabase()).assess_world_item("user-1", {
        "id": "event-3",
        "title": "New AI research platform announced",
        "summary": "A new platform is available for researchers.",
        "source": "Research publication",
        "link": "https://example.test/research",
        "timestamp": "2026-11-04T00:00:00Z",
        "confidence": 0.8,
        "topic": "ai",
    })

    assert assessment["technology_relevance"]["level"] == "Potential"
    assert assessment["technology_relevance"]["matches"] == []
    assert assessment["project_impact"]["items"] == []
    assert "does not explicitly match" in assessment["technology_relevance"]["assessment"]
