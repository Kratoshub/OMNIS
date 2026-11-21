from dataclasses import dataclass, field
from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Project:
    id: str
    user_id: str
    name: str
    root_path: str
    repository_root: str
    languages: list[str]
    frameworks: list[str]
    package_managers: list[str]
    is_git_repository: bool
    summary: str | None = None
    is_active: bool = False
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True)
class ProjectFile:
    project_id: str
    path: str
    kind: str
    language: str | None
    is_entry_point: bool
    is_configuration: bool
    content_hash: str | None = None


@dataclass(frozen=True)
class ProjectDependency:
    project_id: str
    name: str
    version: str | None
    source_file: str
    dependency_type: str


@dataclass(frozen=True)
class ProjectSymbol:
    project_id: str
    file_path: str
    name: str
    kind: str
    line: int
    signature: str | None = None


@dataclass(frozen=True)
class ProjectDependencyEdge:
    project_id: str
    source_path: str
    target_path: str
    import_name: str | None = None


@dataclass(frozen=True)
class ProjectSemanticEdge:
    project_id: str
    source_file: str
    source_symbol: str | None
    target_file: str | None
    target_symbol: str
    kind: str
    line: int
    confidence: float = 0.5


@dataclass(frozen=True)
class ProjectInheritance:
    project_id: str
    child_file: str
    child_symbol: str
    parent_symbol: str
    parent_file: str | None
    kind: str
    line: int


@dataclass(frozen=True)
class ProjectAnalysis:
    root_path: str
    repository_root: str
    name: str
    languages: list[str]
    frameworks: list[str]
    package_managers: list[str]
    is_git_repository: bool
    files: list[ProjectFile]
    dependencies: list[ProjectDependency]
    entry_points: list[str]
    configuration_files: list[str]
    folders: list[str]
    symbols: list[ProjectSymbol] = field(default_factory=list)
    dependency_edges: list[ProjectDependencyEdge] = field(default_factory=list)
    semantic_edges: list[ProjectSemanticEdge] = field(default_factory=list)
    inheritances: list[ProjectInheritance] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{self.name} is a {', '.join(self.languages) or 'unknown-language'} project "
            f"using {', '.join(self.frameworks) or 'no detected framework'} and "
            f"{', '.join(self.package_managers) or 'no detected package manager'}. "
            f"It contains {len(self.files)} files, {len(self.dependencies)} dependencies, "
            f"and {'is' if self.is_git_repository else 'is not'} a Git repository."
        )
