from app.intelligence.explainability import ExplainabilityGraph


def test_explainability_graph_connects_evidence_and_reflection():
    trace = ExplainabilityGraph().build(
        "request-1",
        "AuthService is used by the login route.",
        {
            "files": [{"path": "auth.py", "language": "Python"}],
            "symbols": [{"file_path": "auth.py", "name": "AuthService", "kind": "class"}],
            "routes": [{"file_path": "routes.py", "name": "login", "kind": "route"}],
            "tests": [{"file_path": "test_auth.py", "name": "test_login", "kind": "function"}],
            "memories": [{"id": "memory-1", "content": "Auth uses sessions"}],
            "executions": [{"id": "run-1", "state": "COMPLETED"}],
        },
        {"assumptions": [], "hallucination_risk": "low"},
        {"verification": {"status": "passed"}},
    )
    assert trace["summary"]["files"] == 1
    assert trace["summary"]["routes"] == 1
    assert trace["summary"]["tests"] == 1
    assert trace["summary"]["verification_available"] is True
    assert any(edge["label"] == "file used" for edge in trace["edges"])
    assert any(node["type"] == "reflection" for node in trace["nodes"])
