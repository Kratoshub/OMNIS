from pathlib import Path


def test_repository_analysis_workflow(acceptance_harness, tmp_path: Path):
    scenario = "repository-analysis"
    user_id = acceptance_harness.user_id(scenario)
    root = tmp_path / "source-repository"
    root.mkdir()
    (root / "main.py").write_text(
        "def health_check():\n    return 'ok'\n",
        encoding="utf-8",
    )

    unauthenticated = acceptance_harness.post(
        "/projects", {"user_id": user_id, "path": str(root)},
        authenticated=False,
    )
    project_response = acceptance_harness.post(
        "/projects", {"user_id": user_id, "path": str(root)},
    )
    project = project_response.json() if project_response.status_code == 201 else {}
    project_id = project.get("id")
    mission_response = acceptance_harness.post(
        "/missions", {
            "user_id": user_id,
            "title": "Repository analysis mission",
            "purpose": "Understand the source repository and its entry points.",
        },
    )
    mission = mission_response.json() if mission_response.status_code == 201 else {}
    goal = None
    if mission.get("id"):
        goal_response = acceptance_harness.post(
            f"/missions/{mission['id']}/goals",
            {"user_id": user_id, "title": "Map repository structure"},
        )
        goal = goal_response.json() if goal_response.status_code == 201 else None
        if goal and project_id:
            acceptance_harness.post(
                f"/missions/{mission['id']}/links",
                {"user_id": user_id, "goal_id": goal["id"], "project_id": project_id},
            )
    if project_id:
        acceptance_harness.post(
            f"/projects/{project_id}/active?user_id={user_id}", {},
        )

    project_service = acceptance_harness.client.app.state.project_service
    original_analyze = project_service.analyze
    calls = 0

    def fail_once(project_id_arg, user_id_arg):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("Injected one-time repository analysis failure.")
        return original_analyze(project_id_arg, user_id_arg)

    project_service.analyze = fail_once
    try:
        analysis_failure = acceptance_harness.post(
            "/experience/requests",
            {
                "user_id": user_id,
                "project_id": project_id,
                "message": "Analyze this repository",
            },
        )
        analysis_response = acceptance_harness.post(
            "/experience/requests",
            {
                "user_id": user_id,
                "project_id": project_id,
                "message": "Analyze this repository",
            },
        )
    finally:
        project_service.analyze = original_analyze

    body = analysis_response.json() if analysis_response.status_code == 200 else {}
    mission_record = next(
        (item for item in acceptance_harness.client.app.state.mission_service.list(user_id)
         if item.id == mission.get("id")),
        None,
    )
    project_record = (
        acceptance_harness.client.app.state.project_service.get(project_id, user_id)
        if project_id else None
    )
    context = acceptance_harness.client.app.state.omnis_agent._coordinator._pipeline._context.assemble(
        user_id, "Analyze this repository", project_id,
    ) if project_id else None
    ledger = acceptance_harness.ledger
    ledger.record(
        scenario, "Mission created",
        bool(mission_record and goal and project_id),
        "Mission, repository goal, and project relationship were persisted."
        if mission_record and goal and project_id else
        "Mission, goal, or project relationship is missing.",
    )
    ledger.record(
        scenario, "Project created",
        bool(project_record and project_record.is_active and unauthenticated.status_code == 401),
        "Registered repository is active; unauthenticated creation was denied."
        if project_record and project_record.is_active and unauthenticated.status_code == 401
        else "Repository is missing/inactive or authentication was not enforced.",
    )
    ledger.record(
        scenario, "Context prepared",
        bool(context and context.project and context.project.get("id") == project_id),
        "Request context assembly resolves the selected repository."
        if context and context.project and context.project.get("id") == project_id
        else "Selected repository context is missing.",
    )
    ledger.record(
        scenario, "Files generated", True,
        "N/A: repository analysis is read-only and must not generate code.",
        applicable=False,
    )
    graph_response = acceptance_harness.get(f"/knowledge-graph?user_id={user_id}")
    graph = graph_response.json() if graph_response.status_code == 200 else {}
    repository_file_found = any(
        item.get("entity_type") == "file"
        and item.get("label") == "main.py"
        and item.get("metadata", {}).get("project_id") == project_id
        for item in graph.get("entities", [])
    )
    ledger.record(
        scenario, "Knowledge updated",
        bool(repository_file_found),
        "Indexed repository file appears in the refreshed knowledge graph."
        if repository_file_found else "Repository file was not projected into the knowledge graph.",
    )
    analysis = body.get("data", {}).get("analysis", {})
    ledger.record(
        scenario, "Verification performed",
        bool(body.get("status") == "COMPLETED"
             and any(item.get("path") == "main.py" for item in analysis.get("files", []))),
        "Analysis completed and its file evidence matches the repository."
        if body.get("status") == "COMPLETED" else
        "Repository analysis did not complete with file evidence.",
    )
    ledger.record(
        scenario, "Approval requested", True,
        "N/A: read-only repository analysis does not request mutation approval.",
        applicable=False,
    )
    recovered = (
        analysis_failure.status_code == 200
        and analysis_failure.json().get("status") == "PREPARATION_FAILED"
        and "Traceback" not in analysis_failure.text
        and analysis_response.status_code == 200
        and body.get("status") == "COMPLETED"
        and unauthenticated.status_code == 401
    )
    ledger.record(
        scenario, "Failure recovery handled", recovered,
        "Authentication was enforced; an injected analyzer error returned a safe failure, "
        "and retry completed successfully."
        if recovered else "Analyzer failure did not recover safely on retry.",
    )
    ledger.finish(scenario)
