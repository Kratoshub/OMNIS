"""OMNIS First-Class Executable Plugin Architecture."""
from app.plugins.core_plugins import build_core_plugin_registry
from app.plugins.sdk import (
    OmnisPlugin,
    OmnisPluginRegistry,
    PluginCapability,
    PluginExecutionEnvelope,
    PluginTenPointSpec,
)

__all__ = [
    "OmnisPlugin",
    "OmnisPluginRegistry",
    "PluginCapability",
    "PluginExecutionEnvelope",
    "PluginTenPointSpec",
    "build_core_plugin_registry",
]
