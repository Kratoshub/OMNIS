from __future__ import annotations

from typing import Protocol

from app.projects.models import (
    Project,
    ProjectAnalysis,
    ProjectDependency,
    ProjectDependencyEdge,
    ProjectFile,
    ProjectSymbol,
)


class ProjectRepository(Protocol):
    def create(self, project: Project) -> Project: ...
    def delete(self, project_id: str, user_id: str) -> bool: ...
    def get(self, project_id: str, user_id: str) -> Project | None: ...
    def list(self, user_id: str) -> list[Project]: ...
    def set_active(self, project_id: str, user_id: str) -> Project: ...
    def replace_analysis(self, project_id: str, files: list[ProjectFile],
                         dependencies: list[ProjectDependency],
                         symbols: list[ProjectSymbol] | None = None,
                         dependency_edges: list[ProjectDependencyEdge] | None = None) -> None: ...
    def save_summary(self, project_id: str, user_id: str, summary: str) -> Project: ...
    def save_profile(self, project_id: str, user_id: str, analysis: ProjectAnalysis) -> Project: ...


class ProjectAnalyzer(Protocol):
    def analyze(self, path: str) -> ProjectAnalysis: ...
