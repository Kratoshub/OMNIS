import pytest


@pytest.mark.parametrize(
    ("scenario", "prompt"),
    (
        ("portfolio", "Build a personal portfolio website"),
        ("todo", "Build a todo app"),
        ("blog", "Build a blog site"),
        ("dashboard", "Create a dashboard"),
        ("rest-api", "Build a REST API"),
    ),
)
def test_autonomous_build_workflows(acceptance_harness, scenario, prompt):
    acceptance_harness.build_workflow(scenario, prompt)
