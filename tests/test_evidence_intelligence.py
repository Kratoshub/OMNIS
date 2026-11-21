from app.intelligence.evidence import EvidenceEngine, ReflectionAgent


def test_evidence_engine_groups_sources_and_reflection_flags_missing():
    report = EvidenceEngine().build([
        {"kind": "repository_file", "path": "app/auth.py", "score": 0.9},
        {"kind": "symbol", "file_path": "app/auth.py", "name": "AuthService", "line": 4},
        {"kind": "memory", "id": "m1", "content": "JWT", "source": "project"},
        {"kind": "execution", "id": "e1", "state": "FAILED"},
    ])
    assert report.evidence_count == 4
    assert report.sources_used == ["files", "symbols", "memories", "executions"]
    reflection = ReflectionAgent().reflect("The answer is success.", report)
    assert reflection["hallucination_risk"] == "low"


def test_reflection_flags_answer_without_evidence():
    reflection = ReflectionAgent().reflect("There is definitely a solution.", EvidenceEngine().build())
    assert reflection["hallucination_risk"] == "high"
    assert "files" in reflection["missing_evidence"]
