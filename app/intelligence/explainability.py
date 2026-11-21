from typing import Any


class ExplainabilityGraph:
    """Builds a stable, UI-friendly trace for one grounded answer."""

    def build(self, request_id: str, answer: str, evidence: dict[str, Any],
              reflection: dict[str, Any], result: dict[str, Any] | None = None) -> dict[str, Any]:
        nodes: list[dict[str, Any]] = [{
            "id": f"answer:{request_id}", "type": "answer", "label": "OMNIS conclusion",
            "detail": answer[:240],
        }]
        edges: list[dict[str, str]] = []
        categories = (
            ("files", "file", "file used"),
            ("symbols", "symbol", "symbol used"),
            ("routes", "route", "route used"),
            ("tests", "test", "test used"),
            ("memories", "memory", "memory used"),
            ("executions", "execution", "execution used"),
        )
        for field, node_type, relation in categories:
            for index, item in enumerate(evidence.get(field, [])):
                label = self._label(item, field)
                node_id = f"{node_type}:{index}:{label}"
                nodes.append({
                    "id": node_id, "type": node_type, "label": label,
                    "detail": self._detail(item),
                })
                edges.append({
                    "source": node_id, "target": f"answer:{request_id}", "label": relation,
                })
        reflection_node = f"reflection:{request_id}"
        nodes.append({
            "id": reflection_node, "type": "reflection", "label": "Reflection findings",
            "detail": self._reflection_detail(reflection),
        })
        edges.append({"source": reflection_node, "target": f"answer:{request_id}", "label": "evaluates"})
        verification = (result or {}).get("verification")
        if verification is not None:
            verification_node = f"verification:{request_id}"
            nodes.append({
                "id": verification_node, "type": "verification", "label": "Verification results",
                "detail": self._detail(verification),
            })
            edges.append({
                "source": verification_node, "target": f"answer:{request_id}", "label": "verifies",
            })
        return {
            "request_id": request_id,
            "nodes": nodes,
            "edges": edges,
            "summary": {
                "files": len(evidence.get("files", [])),
                "symbols": len(evidence.get("symbols", [])),
                "routes": len(evidence.get("routes", [])),
                "tests": len(evidence.get("tests", [])),
                "memories": len(evidence.get("memories", [])),
                "executions": len(evidence.get("executions", [])),
                "reflection_findings": len(reflection.get("assumptions", [])),
                "verification_available": verification is not None,
            },
            "reflection": reflection,
            "verification": verification,
        }

    @staticmethod
    def _label(item: Any, field: str) -> str:
        if not isinstance(item, dict):
            return field
        return str(
            item.get("path") or item.get("file_path") or item.get("name")
            or item.get("id") or item.get("command") or field
        )

    @staticmethod
    def _detail(item: Any) -> str:
        if isinstance(item, dict):
            parts = [f"{key}: {value}" for key, value in item.items()
                     if key in {"kind", "line", "source", "state", "exit_code", "content", "score"}]
            return " | ".join(parts)[:300]
        return str(item)[:300]

    @staticmethod
    def _reflection_detail(reflection: dict[str, Any]) -> str:
        risk = reflection.get("hallucination_risk", "unknown")
        findings = reflection.get("assumptions", [])
        return f"Risk: {risk}. " + ("; ".join(map(str, findings)) if findings else "No assumptions recorded.")
