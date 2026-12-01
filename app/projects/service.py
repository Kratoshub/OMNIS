from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from app.memory.service import MemoryService
from app.projects.models import Project, ProjectAnalysis
from app.projects.ports import ProjectAnalyzer, ProjectRepository


class ProjectNotFoundError(LookupError):
    pass


class ProjectService:
    def __init__(self, repository: ProjectRepository, analyzer: ProjectAnalyzer,
                 memory: MemoryService, background_indexing: bool = False, jobs=None):
        self._repository = repository
        self._analyzer = analyzer
        self._memory = memory
        self._jobs = jobs
        self._indexer = (
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="omnis-index")
            if background_indexing else None
        )

    def register(self, user_id: str, path: str) -> Project:
        analysis = self._analyzer.analyze(path)
        project = Project(
            id=str(uuid4()), user_id=user_id, name=analysis.name,
            root_path=analysis.root_path, repository_root=analysis.repository_root,
            languages=analysis.languages, frameworks=analysis.frameworks,
            package_managers=analysis.package_managers,
            is_git_repository=analysis.is_git_repository,
        )
        self._repository.create(project)
        self._repository.replace_analysis(
            project.id,
            [file.__class__(project.id, file.path, file.kind, file.language,
                             file.is_entry_point, file.is_configuration, file.content_hash)
             for file in analysis.files],
            [dependency.__class__(project.id, dependency.name, dependency.version,
                                  dependency.source_file, dependency.dependency_type)
             for dependency in analysis.dependencies],
            [symbol.__class__(project.id, symbol.file_path, symbol.name, symbol.kind,
                              symbol.line, symbol.signature) for symbol in analysis.symbols],
            [edge.__class__(project.id, edge.source_path, edge.target_path, edge.import_name)
             for edge in analysis.dependency_edges],
            [edge.__class__(project.id, edge.source_file, edge.source_symbol, edge.target_file,
                            edge.target_symbol, edge.kind, edge.line, edge.confidence)
             for edge in analysis.semantic_edges],
            [item.__class__(project.id, item.child_file, item.child_symbol, item.parent_symbol,
                            item.parent_file, item.kind, item.line)
             for item in analysis.inheritances],
        )
        self._store_knowledge(project, analysis)
        return project

    def create_named(self, user_id: str, name: str, projects_root: Path) -> Project:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("project name must not be empty")
        if Path(clean_name).name != clean_name:
            raise ValueError("project name must be a single directory name")
        root = projects_root.expanduser().resolve() / clean_name
        root.mkdir(parents=True, exist_ok=True)
        project = Project(
            id=str(uuid4()), user_id=user_id, name=clean_name,
            root_path=str(root), repository_root=str(root),
            languages=[], frameworks=[], package_managers=[],
            is_git_repository=False,
        )
        self._repository.create(project)
        if self._jobs:
            self._jobs.submit("repository_index", {"project_id": project.id, "user_id": project.user_id},
                              project.user_id, idempotency_key=f"repository-index:{project.id}")
        elif self._indexer:
            self._index_async(project)
        else:
            self._index(project)
        return project

    def unregister(self, project_id: str, user_id: str) -> None:
        if not self._repository.delete(project_id, user_id):
            raise ProjectNotFoundError(project_id)

    def get(self, project_id: str, user_id: str) -> Project:
        project = self._repository.get(project_id, user_id)
        if project is None:
            raise ProjectNotFoundError(project_id)
        return project

    def _index_async(self, project: Project) -> None:
        if self._indexer is None:
            return
        self._indexer.submit(self._index, project)

    def close(self) -> None:
        if self._indexer:
            self._indexer.shutdown(wait=True, cancel_futures=True)

    def register_job_handler(self) -> None:
        if self._jobs:
            self._jobs.register("repository_index", self._run_index_job)

    def _run_index_job(self, payload: dict) -> None:
        project = self.get(payload["project_id"], payload["user_id"])
        self._index(project)

    def _index(self, project: Project) -> None:
        analysis = self._analyzer.analyze(project.root_path)
        self._repository.replace_analysis(
            project.id,
            [file.__class__(project.id, file.path, file.kind, file.language,
                             file.is_entry_point, file.is_configuration, file.content_hash)
             for file in analysis.files],
            [dependency.__class__(project.id, dependency.name, dependency.version,
                                  dependency.source_file, dependency.dependency_type)
             for dependency in analysis.dependencies],
            [symbol.__class__(project.id, symbol.file_path, symbol.name, symbol.kind,
                              symbol.line, symbol.signature) for symbol in analysis.symbols],
            [edge.__class__(project.id, edge.source_path, edge.target_path, edge.import_name)
             for edge in analysis.dependency_edges],
            [edge.__class__(project.id, edge.source_file, edge.source_symbol, edge.target_file,
                            edge.target_symbol, edge.kind, edge.line, edge.confidence)
             for edge in analysis.semantic_edges],
            [item.__class__(project.id, item.child_file, item.child_symbol, item.parent_symbol,
                            item.parent_file, item.kind, item.line)
             for item in analysis.inheritances],
        )
        self._repository.save_profile(project.id, project.user_id, analysis)
        self._memory.store(
            content=analysis.summary(), user_id=project.user_id, type="project",
            source="repository_index", confidence=0.9, importance=0.8,
            scope="project", provenance={"project_id": project.id},
            project_id=project.id,
        )
        self._store_knowledge(project, analysis)

    def _store_knowledge(self, project: Project, analysis: ProjectAnalysis) -> None:
        architecture = "; ".join(
            f"{edge.source_path} depends on {edge.target_path}"
            for edge in analysis.dependency_edges
        ) or "No internal dependency edges detected."
        self._memory.store(
            content=(
                f"Repository architecture for {project.name}: {analysis.summary()} "
                f"{architecture}"
            ),
            user_id=project.user_id, type="project", source="repository_architecture",
            confidence=0.85, importance=0.85, scope="project",
            provenance={"project_id": project.id, "kind": "architecture"},
            project_id=project.id,
        )

    def list(self, user_id: str) -> list[Project]:
        return self._repository.list(user_id)

    def set_active(self, project_id: str, user_id: str) -> Project:
        try:
            return self._repository.set_active(project_id, user_id)
        except LookupError as exc:
            raise ProjectNotFoundError(project_id) from exc

    def analyze(self, project_id: str, user_id: str) -> ProjectAnalysis:
        project = self.get(project_id, user_id)
        analysis = self._analyzer.analyze(project.root_path)
        self._repository.replace_analysis(
            project.id,
            [file.__class__(project.id, file.path, file.kind, file.language,
                             file.is_entry_point, file.is_configuration, file.content_hash)
             for file in analysis.files],
            [dependency.__class__(project.id, dependency.name, dependency.version,
                                  dependency.source_file, dependency.dependency_type)
             for dependency in analysis.dependencies],
            [symbol.__class__(project.id, symbol.file_path, symbol.name, symbol.kind,
                              symbol.line, symbol.signature) for symbol in analysis.symbols],
            [edge.__class__(project.id, edge.source_path, edge.target_path, edge.import_name)
             for edge in analysis.dependency_edges],
            [edge.__class__(project.id, edge.source_file, edge.source_symbol, edge.target_file,
                            edge.target_symbol, edge.kind, edge.line, edge.confidence)
             for edge in analysis.semantic_edges],
            [item.__class__(project.id, item.child_file, item.child_symbol, item.parent_symbol,
                            item.parent_file, item.kind, item.line)
             for item in analysis.inheritances],
        )
        self._repository.save_profile(project.id, project.user_id, analysis)
        return analysis

    def symbols(self, project_id: str, user_id: str) -> list[dict[str, object]]:
        self.get(project_id, user_id)
        return self._repository.symbols(project_id)

    def architecture(self, project_id: str, user_id: str) -> dict[str, object]:
        self.get(project_id, user_id)
        return self._repository.architecture(project_id)

    def graph(self, project_id: str, user_id: str, view: str = "architecture",
              query: str | None = None) -> dict[str, object]:
        self.get(project_id, user_id)
        if view not in {"architecture", "dependency", "route", "service", "database", "test"}:
            raise ValueError(f"unsupported graph view: {view}")
        return self._repository.graph(project_id, view, query)

    def save_summary(self, project_id: str, user_id: str, summary: str) -> Project:
        project = self.get(project_id, user_id)
        normalized = summary.strip()
        updated = self._repository.save_summary(project_id, user_id, normalized)
        if normalized:
            self._memory.store(
                content=normalized, user_id=user_id, type="project", source="project_summary",
                confidence=0.9, importance=0.8, scope="project",
                provenance={"project_id": project_id, "root_path": project.root_path},
                project_id=project_id,
            )
        return updated

    def generate_summary(self, project_id: str, user_id: str) -> Project:
        project = self.get(project_id, user_id)
        analysis = self.analyze(project_id, user_id)
        summary = analysis.summary()
        updated = self.save_summary(project_id, user_id, summary)
        self._memory.store(
            content=summary, user_id=user_id, type="project", source="project_analysis",
            confidence=0.9, importance=0.8, scope="project",
            provenance={"project_id": project_id, "root_path": project.root_path},
            project_id=project_id,
        )
        return updated

    def add_note(self, project_id: str, user_id: str, content: str, kind: str) -> None:
        self.get(project_id, user_id)
        self._memory.store(
            content=content, user_id=user_id, type="project", source=f"project_{kind}",
            confidence=1.0, importance=0.8, scope="project",
            provenance={"project_id": project_id, "kind": kind}, project_id=project_id,
        )

    def context(self, project_id: str, user_id: str, query: str, limit: int = 10):
        self.get(project_id, user_id)
        return self._memory.search(query=query, user_id=user_id, limit=limit,
                                   scope="project", project_id=project_id)
