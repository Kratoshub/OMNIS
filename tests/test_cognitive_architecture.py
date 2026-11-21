from app.cognition import CognitiveArchitecture
from app.cognition.models import CognitiveLayer
from app.intelligence.models import TaskCategory


def test_cognitive_layers_coordinate_coding_and_verification():
    architecture = CognitiveArchitecture()
    assert architecture.layers_for(TaskCategory.CODING) == (
        CognitiveLayer.INTELLIGENCE,
        CognitiveLayer.CONTROL,
    )
    exchange = architecture.prepare("implement auth", TaskCategory.CODING)
    payload = exchange.as_dict()
    assert payload["structured_output"]["requires_verification"] is True
    assert payload["structured_output"]["handoff_order"] == [
        "intelligence", "control",
    ]


def test_cognitive_assignments_cover_omnis_philosophy():
    assignments = CognitiveArchitecture().assignments()
    assert assignments["awareness"] == "llama3.1:8b"
    assert assignments["intelligence"] == "deepseek-r1:14b"
    assert assignments["control"] == "action_dispatcher/execution_engine"
    assert assignments["will"] == "mission_engine"
    assert assignments["knowledge"] == "memory_engine/knowledge_graph/embedding_engine"
    assert assignments["coding"] == "qwen2.5-coder:14b"


def test_model_overrides_are_isolated_per_architecture_instance():
    customized = CognitiveArchitecture(model_assignments={"coding": "custom-model"})

    assert customized.assignments()["coding"] == "custom-model"
    assert CognitiveArchitecture().assignments()["coding"] == "qwen2.5-coder:14b"
