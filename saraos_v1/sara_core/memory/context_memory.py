"""
sara_core/memory/context_memory.py
────────────────────────────────────
Persistent context and conversation memory.

Backends:
  - SQLite (default, production)
  - JSON  (dev/portable)

Stores:
  - Conversation history (session + persistent)
  - User preferences
  - Named facts ("remember that my name is…")
"""

import asyncio
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("sara_os.memory")


class ContextMemory:
    """
    Manages Sara's short-term and long-term memory.
    """

    def __init__(self, config: dict):
        cfg = config.get("memory", {})
        self.backend    = cfg.get("backend", "sqlite")
        self.db_path    = Path(cfg.get("db_path", "/var/lib/sara/memory.db"))
        self.max_history = int(cfg.get("session_history_limit", 20))
        self._history: list[dict] = []       # in-memory session history
        self._prefs: dict = {}
        self._facts: dict = {}
        self._setup_storage()

    # ── Setup ──────────────────────────────────────────────

    def _setup_storage(self):
        if self.backend == "sqlite":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._create_tables()
            self._load_from_db()
        else:
            self._json_path = self.db_path.with_suffix(".json")
            self._load_from_json()
        log.info(f"✅ Memory backend: {self.backend} | {len(self._facts)} facts loaded.")

    def _create_tables(self):
        cur = self._conn.cursor()
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS history (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                role      TEXT NOT NULL,
                content   TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS preferences (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS facts (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)
        self._conn.commit()

    def _load_from_db(self):
        cur = self._conn.cursor()
        rows = cur.execute(
            "SELECT role, content FROM history ORDER BY id DESC LIMIT ?",
            (self.max_history,)
        ).fetchall()
        self._history = [{"role": r, "content": c} for r, c in reversed(rows)]
        self._prefs   = dict(cur.execute("SELECT key, value FROM preferences").fetchall())
        self._facts   = dict(cur.execute("SELECT key, value FROM facts").fetchall())

    def _load_from_json(self):
        if self._json_path.exists():
            data = json.loads(self._json_path.read_text())
            self._history = data.get("history", [])[-self.max_history:]
            self._prefs   = data.get("preferences", {})
            self._facts   = data.get("facts", {})

    # ── Public API ─────────────────────────────────────────

    def add_message(self, role: str, content: str):
        """Add a message to conversation history (user or assistant)."""
        entry = {
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
        }
        self._history.append(entry)
        # Trim to max
        if len(self._history) > self.max_history:
            self._history = self._history[-self.max_history:]

        if self.backend == "sqlite":
            self._conn.execute(
                "INSERT INTO history (role, content, timestamp) VALUES (?,?,?)",
                (role, content, entry["timestamp"]),
            )
            self._conn.commit()
        else:
            self._save_json()

    def get_history(self, n: int = 10) -> list[dict]:
        """Return last N messages."""
        return self._history[-n:]

    def get_history_as_string(self, n: int = 6) -> str:
        msgs = self.get_history(n)
        lines = [f"{m['role'].capitalize()}: {m['content']}" for m in msgs]
        return "\n".join(lines)

    # ── Preferences ────────────────────────────────────────

    def set_preference(self, key: str, value: Any):
        self._prefs[key] = str(value)
        if self.backend == "sqlite":
            self._conn.execute(
                "INSERT OR REPLACE INTO preferences (key, value) VALUES (?,?)",
                (key, str(value)),
            )
            self._conn.commit()
        else:
            self._save_json()

    def get_preference(self, key: str, default: Any = None) -> Optional[str]:
        return self._prefs.get(key, default)

    # ── Facts ("Remember that…") ───────────────────────────

    def remember(self, key: str, value: str):
        self._facts[key] = value
        if self.backend == "sqlite":
            self._conn.execute(
                "INSERT OR REPLACE INTO facts (key, value) VALUES (?,?)",
                (key, value),
            )
            self._conn.commit()
        else:
            self._save_json()

    def recall(self, key: str) -> Optional[str]:
        return self._facts.get(key)

    def all_facts(self) -> dict:
        return dict(self._facts)

    # ── Helpers ────────────────────────────────────────────

    def _save_json(self):
        data = {
            "history": self._history,
            "preferences": self._prefs,
            "facts": self._facts,
        }
        self._json_path.write_text(json.dumps(data, indent=2))

    def clear_session(self):
        """Clear in-memory history (does NOT delete persistent storage)."""
        self._history.clear()
        log.info("Session memory cleared.")
