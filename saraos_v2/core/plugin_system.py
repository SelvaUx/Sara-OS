import asyncio
import importlib
import importlib.util
import inspect
import json
import logging
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Type

from core import event_bus, metrics

logger = logging.getLogger("sara.plugins")

@dataclass
class PluginInfo:
    """Plugin metadata."""
    name: str
    version: str
    description: str
    author: str
    intents: List[str]
    enabled: bool = True
    priority: int = 0

class SaraPlugin(ABC):
    """Base class for all Sara plugins."""
    
    info: PluginInfo
    
    def __init__(self):
        self._enabled = True
    
    @abstractmethod
    async def execute(self, intent: str, params: Dict[str, Any]) -> tuple[bool, str]:
        """Execute plugin action. Returns (success, response)."""
        pass
    
    async def initialize(self):
        """Called when plugin is loaded."""
        pass
    
    async def shutdown(self):
        """Called when plugin is unloaded."""
        pass
    
    async def can_handle(self, intent: str) -> bool:
        """Check if plugin can handle intent."""
        return intent in self.info.intents
    
    def enable(self):
        self._enabled = True
    
    def disable(self):
        self._enabled = False
    
    @property
    def enabled(self) -> bool:
        return self._enabled

class PluginManager:
    """Manages plugin lifecycle and execution."""
    
    def __init__(self, plugins_dir: Path):
        self.plugins_dir = plugins_dir
        self.plugins: Dict[str, SaraPlugin] = {}
        self._intent_map: Dict[str, List[SaraPlugin]] = {}
        self._watcher_task: Optional[asyncio.Task] = None
    
    async def initialize(self):
        """Load all plugins from plugins directory."""
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        
        # Add plugins dir to path
        if str(self.plugins_dir) not in sys.path:
            sys.path.insert(0, str(self.plugins_dir))
        
        # Load all .py files
        for plugin_file in sorted(self.plugins_dir.glob("*.py")):
            if plugin_file.name.startswith("_"):
                continue
            await self.load_plugin(plugin_file)
        
        # Load plugin packages
        for plugin_dir in sorted(self.plugins_dir.iterdir()):
            if plugin_dir.is_dir() and (plugin_dir / "__init__.py").exists():
                await self.load_plugin_from_package(plugin_dir)
        
        logger.info(f"Loaded {len(self.plugins)} plugins")
        
        # Start file watcher for hot-loading
        self._watcher_task = asyncio.create_task(self._watch_plugins())
    
    async def load_plugin(self, path: Path) -> Optional[SaraPlugin]:
        """Load a single plugin from file."""
        try:
            module_name = f"sara_plugin_{path.stem}"
            spec = importlib.util.spec_from_file_location(module_name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            
            # Find plugin class
            plugin_class = self._find_plugin_class(module)
            if plugin_class:
                plugin = plugin_class()
                await plugin.initialize()
                
                name = plugin.info.name
                self.plugins[name] = plugin
                
                # Update intent map
                for intent in plugin.info.intents:
                    if intent not in self._intent_map:
                        self._intent_map[intent] = []
                    self._intent_map[intent].append(plugin)
                    self._intent_map[intent].sort(
                        key=lambda p: p.info.priority, 
                        reverse=True
                    )
                
                await event_bus.emit("plugin_loaded", name)
                logger.info(f"Plugin loaded: {name} v{plugin.info.version}")
                return plugin
                
        except Exception as e:
            logger.error(f"Failed to load plugin {path}: {e}")
            await event_bus.emit("plugin_error", {"file": str(path), "error": str(e)})
        
        return None
    
    async def load_plugin_from_package(self, package_dir: Path) -> Optional[SaraPlugin]:
        """Load plugin from package directory."""
        try:
            module_name = package_dir.name
            if str(package_dir.parent) not in sys.path:
                sys.path.insert(0, str(package_dir.parent))
            
            module = importlib.import_module(module_name)
            plugin_class = self._find_plugin_class(module)
            
            if plugin_class:
                plugin = plugin_class()
                await plugin.initialize()
                
                name = plugin.info.name
                self.plugins[name] = plugin
                
                for intent in plugin.info.intents:
                    if intent not in self._intent_map:
                        self._intent_map[intent] = []
                    self._intent_map[intent].append(plugin)
                    self._intent_map[intent].sort(
                        key=lambda p: p.info.priority,
                        reverse=True
                    )
                
                await event_bus.emit("plugin_loaded", name)
                logger.info(f"Plugin loaded: {name}")
                return plugin
                
        except Exception as e:
            logger.error(f"Failed to load package {package_dir}: {e}")
        
        return None
    
    async def unload_plugin(self, name: str) -> bool:
        """Unload a plugin."""
        if name not in self.plugins:
            return False
        
        plugin = self.plugins[name]
        await plugin.shutdown()
        
        # Remove from intent map
        for intent in plugin.info.intents:
            if intent in self._intent_map:
                self._intent_map[intent] = [
                    p for p in self._intent_map[intent] 
                    if p.info.name != name
                ]
        
        del self.plugins[name]
        await event_bus.emit("plugin_unloaded", name)
        logger.info(f"Plugin unloaded: {name}")
        return True
    
    async def reload_plugin(self, name: str) -> bool:
        """Reload a plugin."""
        if name not in self.plugins:
            return False
        
        plugin = self.plugins[name]
        path = self.plugins_dir / f"{name.lower().replace(' ', '_')}.py"
        
        await self.unload_plugin(name)
        
        if path.exists():
            await self.load_plugin(path)
            return True
        return False
    
    async def execute_intent(self, intent: str, params: Dict[str, Any]) -> tuple[bool, str]:
        """Execute intent across all capable plugins."""
        plugins = self._intent_map.get(intent, [])
        
        for plugin in plugins:
            if not plugin.enabled:
                continue
            
            try:
                await metrics.record("plugin_execution", 1)
                success, response = await asyncio.wait_for(
                    plugin.execute(intent, params),
                    timeout=30.0
                )
                
                if success:
                    await event_bus.emit("intent_executed", {
                        "intent": intent,
                        "plugin": plugin.info.name,
                        "params": params
                    })
                    return True, response
                    
            except asyncio.TimeoutError:
                logger.warning(f"Plugin {plugin.info.name} timed out")
            except Exception as e:
                logger.error(f"Plugin {plugin.info.name} execution failed: {e}")
        
        return False, f"No plugin could handle intent: {intent}"
    
    def get_plugin_info(self) -> List[Dict[str, Any]]:
        """Get info for all plugins."""
        return [
            {
                "name": p.info.name,
                "version": p.info.version,
                "description": p.info.description,
                "author": p.info.author,
                "intents": p.info.intents,
                "enabled": p.enabled
            }
            for p in self.plugins.values()
        ]
    
    async def _watch_plugins(self):
        """Watch plugin directory for changes (hot-loading)."""
        import hashlib
        
        file_hashes: Dict[Path, str] = {}
        
        while True:
            try:
                for plugin_file in self.plugins_dir.glob("*.py"):
                    if plugin_file.name.startswith("_"):
                        continue
                    
                    content = plugin_file.read_bytes()
                    file_hash = hashlib.md5(content).hexdigest()
                    
                    if plugin_file in file_hashes:
                        if file_hashes[plugin_file] != file_hash:
                            # File changed
                            name = plugin_file.stem.replace("_", " ").title()
                            logger.info(f"Plugin changed: {name}")
                            await self.reload_plugin(name)
                    
                    file_hashes[plugin_file] = file_hash
                
                await asyncio.sleep(5)  # Check every 5 seconds
                
            except Exception as e:
                logger.error(f"Plugin watcher error: {e}")
                await asyncio.sleep(10)
    
    def _find_plugin_class(self, module) -> Optional[Type[SaraPlugin]]:
        """Find SaraPlugin subclass in module."""
        for name, obj in inspect.getmembers(module):
            if (inspect.isclass(obj) and 
                issubclass(obj, SaraPlugin) and 
                obj is not SaraPlugin and
                hasattr(obj, 'info')):
                return obj
        return None
    
    async def shutdown(self):
        """Unload all plugins."""
        if self._watcher_task:
            self._watcher_task.cancel()
            try:
                await self._watcher_task
            except asyncio.CancelledError:
                pass
        
        for plugin in list(self.plugins.values()):
            await plugin.shutdown()
        
        self.plugins.clear()
        self._intent_map.clear()
