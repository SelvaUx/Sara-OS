import asyncio
import json
import logging
import os
import sqlite3
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union

import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/opt/sara/logs/sara.log')
    ]
)

class SaraState(Enum):
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    EXECUTING = "executing"
    ERROR = "error"

@dataclass
class SaraConfig:
    """Central configuration for SaraOS."""
    # Paths
    base_dir: Path = Path("/opt/sara")
    models_dir: Path = Path("/opt/sara/models")
    config_dir: Path = Path("/opt/sara/config")
    plugins_dir: Path = Path("/opt/sara/plugins")
    logs_dir: Path = Path("/opt/sara/logs")
    
    # AI Models
    primary_llm: str = "llama3"
    secondary_llm: str = "mistral"
    stt_model: str = "base"
    tts_voice: str = "en_US-amy-medium"
    wake_word_model: str = "hey-sara"
    
    # Audio
    sample_rate: int = 16000
    channels: int = 1
    chunk_duration_ms: int = 30
    
    # UI
    fullscreen: bool = True
    theme: str = "dark"
    accent_color: str = "#00d4ff"
    
    # System
    auto_start: bool = True
    log_level: str = "INFO"
    max_context_length: int = 4096
    
    @classmethod
    def from_file(cls, path: Path) -> "SaraConfig":
        if path.exists():
            with open(path, 'r') as f:
                data = json.load(f)
            return cls(**data)
        return cls()
    
    def to_file(self, path: Path):
        with open(path, 'w') as f:
            json.dump(self.__dict__, f, indent=2, default=str)

class EventBus:
    """Async event bus for component communication."""
    def __init__(self):
        self._subscribers: Dict[str, List[Callable]] = {}
        self._lock = asyncio.Lock()
    
    def subscribe(self, event_type: str, callback: Callable):
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(callback)
    
    def unsubscribe(self, event_type: str, callback: Callable):
        if event_type in self._subscribers:
            self._subscribers[event_type] = [
                cb for cb in self._subscribers[event_type] 
                if cb != callback
            ]
    
    async def emit(self, event_type: str, data: Any = None):
        async with self._lock:
            callbacks = self._subscribers.get(event_type, []).copy()
        for callback in callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    asyncio.create_task(callback(data))
                else:
                    callback(data)
            except Exception as e:
                logging.error(f"Event handler error for {event_type}: {e}")

class MetricsCollector:
    """Collects system and pipeline metrics."""
    def __init__(self):
        self.metrics: Dict[str, List[Tuple[float, Any]]] = {}
        self._lock = asyncio.Lock()
    
    async def record(self, metric_name: str, value: Any):
        async with self._lock:
            if metric_name not in self.metrics:
                self.metrics[metric_name] = []
            self.metrics[metric_name].append((time.time(), value))
            # Keep last 1000 entries
            self.metrics[metric_name] = self.metrics[metric_name][-1000:]
    
    async def get_stats(self, metric_name: str, window_seconds: float = 60.0) -> Dict[str, Any]:
        async with self._lock:
            entries = self.metrics.get(metric_name, [])
            cutoff = time.time() - window_seconds
            recent = [v for t, v in entries if t > cutoff]
            if not recent:
                return {}
            return {
                "count": len(recent),
                "mean": np.mean(recent) if isinstance(recent[0], (int, float)) else None,
                "min": np.min(recent) if isinstance(recent[0], (int, float)) else None,
                "max": np.max(recent) if isinstance(recent[0], (int, float)) else None,
            }

class SecurityManager:
    """Manages command security and permissions."""
    DANGEROUS_PATTERNS = [
        r"rm\s+-rf\s+/",
        r"mkfs\.",
        r"dd\s+if=",
        r">\s*/dev/sd",
        r":(){ :|:& };:",
        r"chmod\s+-R\s+777\s+/",
    ]
    
    WHITELISTED_COMMANDS = {
        "open", "close", "launch", "start", "stop",
        "volume", "brightness", "mute", "unmute",
        "shutdown", "reboot", "restart", "sleep",
        "wifi", "bluetooth", "network",
        "create", "delete", "move", "copy", "list",
        "search", "find", "show", "hide",
        "play", "pause", "next", "previous",
        "time", "date", "weather", "status",
        "increase", "decrease", "set", "get",
    }
    
    def __init__(self):
        self.command_log: List[Dict[str, Any]] = []
        self._lock = asyncio.Lock()
    
    async def validate_command(self, command: str) -> Tuple[bool, str]:
        """Returns (is_safe, reason)."""
        import re
        # Check dangerous patterns
        for pattern in self.DANGEROUS_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                return False, f"Dangerous pattern detected: {pattern}"
        
        # Check whitelist
        cmd_parts = command.lower().split()
        if cmd_parts and cmd_parts[0] not in self.WHITELISTED_COMMANDS:
            return False, f"Command '{cmd_parts[0]}' not in whitelist"
        
        return True, "OK"
    
    async def log_command(self, command: str, result: str, user: str = "sara_user"):
        async with self._lock:
            self.command_log.append({
                "timestamp": datetime.now().isoformat(),
                "user": user,
                "command": command,
                "result": result
            })

# Global instances
event_bus = EventBus()
metrics = MetricsCollector()
security = SecurityManager()
