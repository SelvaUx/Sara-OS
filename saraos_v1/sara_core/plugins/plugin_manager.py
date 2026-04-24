"""
sara_core/plugins/plugin_manager.py
─────────────────────────────────────
Dynamic plugin loader for Sara OS.

Each plugin is a Python class that:
  - Inherits from SaraPlugin
  - Declares: name, supported_intents
  - Implements: execute(intent, memory) → str
"""

import importlib
import importlib.util
import logging
import sys
from pathlib import Path
from typing import Optional

from sara_core.nlp.intent_engine import Intent

log = logging.getLogger("sara_os.plugins")


# ── Base Plugin Class ──────────────────────────────────────

class SaraPlugin:
    """All plugins must inherit from this base class."""

    name: str = "unnamed_plugin"
    description: str = ""
    supported_intents: list[str] = []
    version: str = "1.0.0"

    def __init__(self, config: dict):
        self.config = config

    async def execute(self, intent: Intent, memory) -> str:
        """
        Process the intent and return a response string.
        Override this in your plugin.
        """
        raise NotImplementedError(f"Plugin '{self.name}' must implement execute().")

    def can_handle(self, intent_name: str) -> bool:
        return intent_name in self.supported_intents


# ── Plugin Manager ─────────────────────────────────────────

class PluginManager:
    """
    Discovers, loads, and dispatches plugins.

    Plugin directories:
      - sara_os/plugins_sample/   (built-in samples)
      - ~/.sara/plugins/          (user plugins)
    """

    def __init__(self, config: dict):
        self.config   = config
        self.registry: dict[str, SaraPlugin] = {}   # intent → plugin
        self._plugins: list[SaraPlugin] = []
        self._dirs: list[Path] = self._resolve_dirs()

    # ── Loading ────────────────────────────────────────────

    def _resolve_dirs(self) -> list[Path]:
        base = Path(__file__).parent.parent.parent
        dirs = [base / self.config.get("plugins", {}).get("directory", "plugins_sample")]
        user_dir = Path.home() / ".sara" / "plugins"
        if user_dir.exists():
            dirs.append(user_dir)
        return dirs

    def load_all(self):
        """Scan plugin directories and load all valid plugins."""
        for directory in self._dirs:
            if not directory.exists():
                continue
            for py_file in directory.glob("*.py"):
                if py_file.name.startswith("_"):
                    continue
                self._load_file(py_file)
        log.info(f"🧩 Plugins loaded: {[p.name for p in self._plugins]}")

    def _load_file(self, path: Path):
        module_name = f"sara_plugin_{path.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (
                    isinstance(attr, type)
                    and issubclass(attr, SaraPlugin)
                    and attr is not SaraPlugin
                ):
                    instance = attr(self.config)
                    self._register(instance)
        except Exception as e:
            log.error(f"Failed to load plugin '{path.name}': {e}")

    def _register(self, plugin: SaraPlugin):
        self._plugins.append(plugin)
        for intent in plugin.supported_intents:
            self.registry[intent] = plugin
        log.info(f"  ✅ Registered plugin: '{plugin.name}' → {plugin.supported_intents}")

    # ── Dispatch ───────────────────────────────────────────

    async def handle(self, intent: Intent, memory) -> Optional[str]:
        """
        Check if any plugin handles this intent.
        Returns response string or None if not handled.
        """
        plugin = self.registry.get(intent.name)
        if plugin:
            log.info(f"🧩 Plugin '{plugin.name}' handling intent '{intent.name}'")
            return await plugin.execute(intent, memory)
        return None

    def list_plugins(self) -> list[dict]:
        return [
            {
                "name": p.name,
                "description": p.description,
                "intents": p.supported_intents,
                "version": p.version,
            }
            for p in self._plugins
        ]
