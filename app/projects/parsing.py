"""Optional semantic parser integrations.

The repository remains functional without optional native parser packages.
Tree-sitter and LSP adapters can be enabled when installed; the filesystem
analyzer supplies the deterministic fallback used by the local-first runtime.
"""

from importlib.util import find_spec


def parser_capabilities() -> dict[str, bool]:
    return {
        "tree_sitter": find_spec("tree_sitter") is not None,
        "language_server_protocol": (
            find_spec("pygls") is not None or find_spec("lsprotocol") is not None
        ),
    }


class SemanticParser:
    """Boundary for richer parsers without coupling services to a package."""

    def capabilities(self) -> dict[str, bool]:
        return parser_capabilities()

    def parse(self, path: str, content: str) -> dict[str, object]:
        return {"path": path, "parser": "ast-fallback", "content_length": len(content)}
