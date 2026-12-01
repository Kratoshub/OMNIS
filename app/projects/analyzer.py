import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from app.projects.models import (
    ProjectAnalysis,
    ProjectDependency,
    ProjectDependencyEdge,
    ProjectFile,
    ProjectInheritance,
    ProjectSemanticEdge,
    ProjectSymbol,
)

IGNORED = {".git", ".venv", "__pycache__", "node_modules", "dist", "build", ".pytest_cache"}
LANGUAGE_BY_SUFFIX = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".html": "HTML", ".css": "CSS", ".java": "Java", ".kt": "Kotlin",
    ".cs": "C#", ".go": "Go", ".rs": "Rust", ".sql": "SQL",
}
CONFIG_NAMES = {
    "pyproject.toml", "requirements.txt", "package.json", "package-lock.json",
    "poetry.lock", ".env.example", "Dockerfile", "docker-compose.yml",
    "pom.xml", "build.gradle", "settings.gradle", "architecture.json",
}
ENTRY_NAMES = {
    "main.py", "__main__.py", "main.js", "index.js", "index.ts", "index.html",
    "app.js", "game.js", "tracker.js", "domain_engine.py", "Program.cs", "main.go",
}


class FilesystemProjectAnalyzer:
    def __init__(self):
        self._file_cache: dict[tuple[str, str], tuple] = {}

    def analyze(self, path: str) -> ProjectAnalysis:
        root = Path(path).expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"project directory does not exist: {root}")
        repository_root = self._repository_root(root)
        files: list[ProjectFile] = []
        dependencies: list[ProjectDependency] = []
        symbols: list[ProjectSymbol] = []
        edges: list[ProjectDependencyEdge] = []
        semantic_edges: list[ProjectSemanticEdge] = []
        inheritances: list[ProjectInheritance] = []
        folders: set[str] = set()
        languages: set[str] = set()
        configuration_files: list[str] = []
        entry_points: list[str] = []
        for item in sorted(root.rglob("*")):
            relative = item.relative_to(root)
            if any(part in IGNORED for part in relative.parts):
                continue
            relative_path = relative.as_posix()
            if item.is_dir():
                folders.add(relative_path)
                continue
            language = LANGUAGE_BY_SUFFIX.get(item.suffix.lower())
            if language:
                languages.add(language)
            is_config = item.name in CONFIG_NAMES
            is_entry = item.name in ENTRY_NAMES or item.name.startswith("main.")
            if is_config:
                configuration_files.append(relative_path)
            if is_entry:
                entry_points.append(relative_path)
            digest = hashlib.sha256(item.read_bytes()).hexdigest()
            files.append(ProjectFile("", relative_path, "file", language, is_entry, is_config, digest))
            cached = self._file_cache.get((relative_path, digest))
            if cached is None:
                file_dependencies = self._dependencies(item, relative_path)
                parsed = self._symbols_and_edges(root, item, relative_path)
                cached = (file_dependencies, *parsed)
                self._file_cache[(relative_path, digest)] = cached
            file_dependencies, file_symbols, file_edges, file_semantic_edges, file_inheritances = cached
            dependencies.extend(file_dependencies)
            symbols.extend(file_symbols)
            edges.extend(file_edges)
            semantic_edges.extend(file_semantic_edges)
            inheritances.extend(file_inheritances)
        symbol_files: dict[str, str] = {}
        for symbol in symbols:
            symbol_files.setdefault(symbol.name, symbol.file_path)
        semantic_edges = [
            edge.__class__(
                edge.project_id, edge.source_file, edge.source_symbol,
                symbol_files.get(edge.target_symbol, edge.target_file),
                edge.target_symbol, edge.kind, edge.line, edge.confidence,
            )
            for edge in semantic_edges
        ]
        frameworks = self._frameworks(root, dependencies)
        package_managers = self._package_managers(root)
        return ProjectAnalysis(
            root_path=str(root), repository_root=str(repository_root), name=root.name,
            languages=sorted(languages), frameworks=sorted(frameworks),
            package_managers=sorted(package_managers), is_git_repository=(repository_root / ".git").exists(),
            files=files, dependencies=dependencies, entry_points=sorted(entry_points),
            configuration_files=sorted(configuration_files), folders=sorted(folders),
            symbols=symbols, dependency_edges=edges, semantic_edges=semantic_edges,
            inheritances=inheritances,
        )

    @staticmethod
    def _symbols_and_edges(root: Path, path: Path, relative_path: str):
        text = path.read_text(encoding="utf-8", errors="ignore")
        symbols: list[ProjectSymbol] = []
        edges: list[ProjectDependencyEdge] = []
        semantic_edges: list[ProjectSemanticEdge] = []
        inheritances: list[ProjectInheritance] = []
        if path.suffix == ".py":
            try:
                tree = ast.parse(text)
                declarations: dict[str, tuple[str, str, int]] = {}
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        kind = "class" if isinstance(node, ast.ClassDef) else "function"
                        symbols.append(ProjectSymbol("", relative_path, node.name, kind, node.lineno))
                        declarations[node.name] = (relative_path, kind, node.lineno)
                        if isinstance(node, ast.ClassDef):
                            for parent in node.bases:
                                parent_name = FilesystemProjectAnalyzer._expression_name(parent)
                                if parent_name:
                                    inheritances.append(ProjectInheritance(
                                        "", relative_path, node.name, parent_name, None,
                                        "implements" if parent_name.startswith("I") else "extends",
                                        node.lineno,
                                    ))
                    elif (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr in {"get", "post", "put", "patch", "delete", "route"}
                    ):
                        symbols.append(ProjectSymbol("", relative_path, node.func.attr, "route", node.lineno))
                imports = [
                    node.module or node.names[0].name
                    for node in ast.walk(tree)
                    if isinstance(node, ast.ImportFrom)
                ] + [
                    alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                    for alias in node.names
                ]
                edges.extend(FilesystemProjectAnalyzer._resolve_edges(root, relative_path, imports))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        called = FilesystemProjectAnalyzer._expression_name(node.func)
                        if called:
                            target = called.rsplit(".", 1)[-1]
                        else:
                            target = ""
                        if called and (target in declarations or target[:1].isupper()):
                            caller = max(
                                (name for name, (_, _, line) in declarations.items()
                                 if line <= node.lineno),
                                key=lambda name: declarations[name][2],
                                default=None,
                            )
                            semantic_edges.append(ProjectSemanticEdge(
                                "", relative_path, caller, None, target, "call", node.lineno, 0.65,
                            ))
                    elif (
                        isinstance(node, ast.Name)
                        and isinstance(node.ctx, ast.Load)
                        and node.id in declarations
                    ):
                        caller = max(
                            (name for name, (_, _, line) in declarations.items()
                             if line <= node.lineno),
                            key=lambda name: declarations[name][2],
                            default=None,
                        )
                        semantic_edges.append(ProjectSemanticEdge(
                            "", relative_path, caller, None, node.id, "reference", node.lineno, 0.8,
                        ))
                imported_symbols = [
                    alias.name for node in ast.walk(tree)
                    if isinstance(node, ast.ImportFrom) for alias in node.names
                ] + [
                    alias.name.rsplit(".", 1)[-1] for node in ast.walk(tree)
                    if isinstance(node, ast.Import) for alias in node.names
                ]
                for imported in imported_symbols:
                    semantic_edges.append(ProjectSemanticEdge(
                        "", relative_path, None, None, imported.rsplit(".", 1)[-1],
                        "reference", 1, 0.55,
                    ))
            except SyntaxError:
                pass
        elif path.suffix.lower() == ".html":
            refs = re.findall(r"""<(?:script[^>]+src|link[^>]+href)=['"]([^'":#?]+)['"]""", text, flags=re.I)
            for ref in refs:
                candidate = (path.parent / ref).resolve()
                if candidate.is_file() and candidate.is_relative_to(root):
                    edges.append(ProjectDependencyEdge("", relative_path, candidate.relative_to(root).as_posix(), ref))
        elif path.suffix.lower() in {".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".cs", ".go", ".rs"}:
            for line_number, line in enumerate(text.splitlines(), 1):
                for pattern, kind in (
                    (r"\bclass\s+([A-Za-z_$][\w$]*)", "class"),
                    (r"\b(?:function|const|let|var)\s+([A-Za-z_$][\w$]*)", "function"),
                    (r"\bexport\s+(?:default\s+)?(?:class|function|const|let|var)\s+([A-Za-z_$][\w$]*)", "export"),
                ):
                    for match in re.finditer(pattern, line):
                        symbols.append(ProjectSymbol("", relative_path, match.group(1), kind, line_number))
                if re.search(r"\b(?:app|router)\.(?:get|post|put|patch|delete|route)\s*\(", line):
                    symbols.append(ProjectSymbol("", relative_path, "route", "route", line_number))
                imports = re.findall(r"""(?:from|import)\s+['"]([^'"]+)['"]""", line)
                edges.extend(FilesystemProjectAnalyzer._resolve_edges(root, relative_path, imports))
        return symbols, edges, semantic_edges, inheritances

    @staticmethod
    def _expression_name(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parent = FilesystemProjectAnalyzer._expression_name(node.value)
            return f"{parent}.{node.attr}" if parent else node.attr
        return None

    @staticmethod
    def _resolve_edges(root: Path, source: str, imports: list[str]):
        edges = []
        source_dir = (root / source).parent
        for imported in imports:
            if not imported.startswith((".", "/")) and not (root / f"{imported}.py").exists():
                continue
            candidate = (
                (root / imported) if not imported.startswith((".", "/"))
                else (source_dir / imported)
            ).resolve()
            options = [candidate, candidate.with_suffix(".py"), candidate.with_suffix(".ts"),
                       candidate.with_suffix(".tsx"), candidate.with_suffix(".js"),
                       candidate / "index.ts", candidate / "index.js"]
            target = next((item for item in options if item.is_file()), None)
            if target:
                edges.append(ProjectDependencyEdge("", source, target.relative_to(root).as_posix(), imported))
        return edges

    @staticmethod
    def _repository_root(root: Path) -> Path:
        for candidate in (root, *root.parents):
            if (candidate / ".git").exists():
                return candidate
        return root

    @staticmethod
    def _package_managers(root: Path) -> set[str]:
        managers: set[str] = set()
        if (root / "package.json").exists():
            managers.add("npm")
        if (root / "yarn.lock").exists():
            managers.add("Yarn")
        if (root / "pnpm-lock.yaml").exists():
            managers.add("pnpm")
        if (root / "pyproject.toml").exists():
            managers.add("Poetry" if (root / "poetry.lock").exists() else "pip")
        if (root / "requirements.txt").exists():
            managers.add("pip")
        if (root / "pom.xml").exists():
            managers.add("Maven")
        if (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
            managers.add("Gradle")
        return managers

    @staticmethod
    def _frameworks(root: Path, dependencies: list[ProjectDependency]) -> set[str]:
        names = {dependency.name.lower() for dependency in dependencies}
        frameworks: set[str] = set()
        checks = {
            "FastAPI": {"fastapi"}, "Django": {"django"}, "Flask": {"flask"},
            "React": {"react"}, "Next.js": {"next"}, "Vue": {"vue"},
            "Spring": {"spring-boot", "spring-core"}, "LangChain": {"langchain"},
            "Electron": {"electron"}, "Node.js": {"node", "express"},
        }
        for framework, markers in checks.items():
            if names & markers:
                frameworks.add(framework)
        if (root / "pyproject.toml").exists() and "FastAPI" not in frameworks:
            text = (root / "pyproject.toml").read_text(encoding="utf-8", errors="ignore").lower()
            if "fastapi" in text:
                frameworks.add("FastAPI")
        if (root / "package.json").exists():
            frameworks.add("Node.js")
        if (root / "index.html").exists():
            html_lower = (root / "index.html").read_text(encoding="utf-8", errors="ignore").lower()
            frameworks.add("HTML5 Canvas" if "<canvas" in html_lower else "HTML5 / Vanilla ES6")
        if (root / "omnis_ui" / "omnis-ui.css").exists():
            frameworks.add("OMNIS UI Pack")
        if (root / "domain_engine.py").exists():
            frameworks.add("Python 3 stdlib")
        if (root / "data" / "app.db").exists():
            frameworks.add("SQLite")
        return frameworks

    @staticmethod
    def _dependencies(path: Path, relative_path: str) -> list[ProjectDependency]:
        try:
            if path.name == "package.json":
                data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
                sections = ("dependencies", "devDependencies", "peerDependencies")
                return [
                    ProjectDependency("", name, str(version), relative_path, "npm")
                    for section in sections for name, version in data.get(section, {}).items()
                ]
            if path.name == "requirements.txt":
                result = []
                for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    match = re.match(r"^\s*([A-Za-z0-9_.-]+)\s*(?:([<>=!~]+)\s*([^;\s]+))?", line)
                    if match and not line.lstrip().startswith("#"):
                        result.append(ProjectDependency("", match.group(1), match.group(3), relative_path, "pip"))
                return result
            if path.name == "pyproject.toml":
                text = path.read_text(encoding="utf-8", errors="ignore")
                names = re.findall(r'["\']([A-Za-z0-9_.-]+)(?:[<>=!~][^"\']*)?["\']', text)
                return [ProjectDependency("", name, None, relative_path, "pyproject") for name in sorted(set(names))]
            if path.name == "package-lock.json":
                data = json.loads(path.read_text(encoding="utf-8"))
                packages = data.get("packages", {})
                return [
                    ProjectDependency("", name.rsplit("node_modules/", 1)[-1], value.get("version"),
                                      relative_path, "npm-lock")
                    for name, value in packages.items() if name and isinstance(value, dict)
                ]
            if path.name == "poetry.lock":
                return [
                    ProjectDependency("", name, version, relative_path, "poetry")
                    for name, version in re.findall(r"name\s*=\s*['\"]([^'\"]+)['\"]\s*\nversion\s*=\s*['\"]([^'\"]+)['\"]", path.read_text(encoding="utf-8", errors="ignore"))
                ]
        except (OSError, ValueError, UnicodeError):
            return []
        return []
