def test_mission_creation_workflow(acceptance_harness):
    scenario = "mission-creation"
    user_id = acceptance_harness.user_id(scenario)
    unauthenticated = acceptance_harness.post(
        "/missions",
        {"user_id": user_id, "title": "Ship product", "purpose": "Deliver a useful product."},
        authenticated=False,
    )
    invalid = acceptance_harness.post(
        "/missions", {"user_id": user_id, "title": "", "purpose": "Deliver a useful product."},
    )
    created = acceptance_harness.post(
        "/missions", {
            "user_id": user_id,
            "title": "Ship product",
            "purpose": "Deliver a useful product.",
        },
    )
    mission = created.json() if created.status_code == 201 else {}
    goal_response = acceptance_harness.post(
        f"/missions/{mission.get('id', 'missing')}/goals",
        {"user_id": user_id, "title": "Complete launch checklist"},
    ) if mission.get("id") else None
    goal = goal_response.json() if goal_response and goal_response.status_code == 201 else {}
    snapshot_response = acceptance_harness.get(
        f"/missions/{mission.get('id', 'missing')}?user_id={user_id}",
    ) if mission.get("id") else None
    snapshot = snapshot_response.json() if snapshot_response and snapshot_response.status_code == 200 else {}
    graph_response = acceptance_harness.get(f"/knowledge-graph?user_id={user_id}")
    graph = graph_response.json() if graph_response.status_code == 200 else {}
    entities = graph.get("entities", [])
    relationships = graph.get("relationships", [])
    ledger = acceptance_harness.ledger

    ledger.record(
        scenario, "Mission created",
        created.status_code == 201 and bool(mission.get("id")),
        f"Mission API returned HTTP {created.status_code}.",
    )
    ledger.record(
        scenario, "Project created", True,
        "N/A: mission creation does not require a repository project.",
        applicable=False,
    )
    ledger.record(
        scenario, "Context prepared",
        bool(snapshot.get("mission", {}).get("purpose")
             and goal.get("id") and snapshot.get("goals")),
        "Mission purpose and goal are available in the persisted snapshot."
        if snapshot.get("mission", {}).get("purpose") and snapshot.get("goals")
        else "Mission context or goal was not persisted.",
    )
    ledger.record(
        scenario, "Files generated", True,
        "N/A: mission creation is a structured-data operation.",
        applicable=False,
    )
    graph_updated = (
        graph_response.status_code == 200
        and any(item.get("entity_type") == "mission"
                and item.get("entity_id") == mission.get("id") for item in entities)
        and any(item.get("entity_type") == "goal"
                and item.get("entity_id") == goal.get("id") for item in entities)
        and any(item.get("source_id") == mission.get("id")
                and item.get("target_id") == goal.get("id") for item in relationships)
    )
    ledger.record(
        scenario, "Knowledge updated", graph_updated,
        "Mission and goal entities with their containment edge appear in the graph."
        if graph_updated else "Mission/goal knowledge graph projection is incomplete.",
    )
    ledger.record(
        scenario, "Verification performed",
        bool(snapshot_response and snapshot_response.status_code == 200
             and snapshot.get("mission", {}).get("id") == mission.get("id")),
        "Mission read-back matches the created persistent record."
        if snapshot.get("mission", {}).get("id") == mission.get("id")
        else "Mission read-back did not match the created record.",
    )
    ledger.record(
        scenario, "Approval requested", True,
        "N/A: mission metadata creation has no code execution or system action.",
        applicable=False,
    )
    recovered = (
        unauthenticated.status_code == 401
        and invalid.status_code == 422
        and created.status_code == 201
    )
    ledger.record(
        scenario, "Failure recovery handled", recovered,
        "Unauthorized and invalid requests were rejected without side effects; a corrected "
        "mission request succeeded."
        if recovered else "Mission creation did not recover from rejected requests.",
    )
    ledger.finish(scenario)


def test_world_awareness_query_workflow(acceptance_harness):
    from autonomous_workflow_acceptance_support import run_world_item_query

    run_world_item_query(
        acceptance_harness,
        "world-awareness",
        "What happened in AI tooling?",
    )
