from __future__ import annotations

from app.projects.models import (
    Project,
    ProjectAnalysis,
    ProjectDependency,
    ProjectDependencyEdge,
    ProjectFile,
    ProjectSymbol,
)


class SQLiteProjectRepository:
    def __init__(self, database):
        self._database = database

    def create(self, project: Project) -> Project:
        self._database.insert_project(project)
        return project

    def delete(self, project_id: str, user_id: str) -> bool:
        return self._database.delete_project(project_id, user_id)

    def get(self, project_id: str, user_id: str) -> Project | None:
        return self._database.get_project(project_id, user_id)

    def list(self, user_id: str) -> list[Project]:
        return self._database.list_projects(user_id)

    def set_active(self, project_id: str, user_id: str) -> Project:
        return self._database.set_active_project(project_id, user_id)

    def replace_analysis(self, project_id: str, files: list[ProjectFile],
                         dependencies: list[ProjectDependency],
                         symbols: list[ProjectSymbol] | None = None,
                         dependency_edges: list[ProjectDependencyEdge] | None = None,
                         semantic_edges=None, inheritances=None) -> None:
        self._database.replace_project_analysis(
            project_id, files, dependencies, symbols, dependency_edges,
            semantic_edges, inheritances,
        )

    def symbols(self, project_id: str) -> list[dict[str, object]]:
        return self._database.project_symbols(project_id)

    def architecture(self, project_id: str) -> dict[str, object]:
        return self._database.project_architecture(project_id)

    def graph(self, project_id: str, view: str = "architecture",
              query: str | None = None) -> dict[str, object]:
        return self._database.project_graph(project_id, view, query)

    def save_summary(self, project_id: str, user_id: str, summary: str) -> Project:
        return self._database.update_project_summary(project_id, user_id, summary)

    def save_profile(self, project_id: str, user_id: str, analysis: ProjectAnalysis) -> Project:
        return self._database.update_project_profile(
            project_id, user_id, analysis.languages, analysis.frameworks,
            analysis.package_managers, analysis.is_git_repository, analysis.summary(),
        )
