import asyncio
import json
import logging
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

from core import SaraConfig, event_bus

logger = logging.getLogger("sara.memory")

class ContextMemory:
    """SQLite-based context and conversation memory."""
    
    def __init__(self, config: SaraConfig):
        self.config = config
        self.db_path = config.base_dir / "data" / "memory.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._conn: Optional[sqlite3.Connection] = None
    
    def initialize(self):
        """Initialize database and tables."""
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        
        # Conversations table
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                timestamp REAL NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                intent TEXT,
                metadata TEXT
            )
        """)
        
        # User preferences table
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS user_preferences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT UNIQUE NOT NULL,
                value TEXT NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        
        # Sessions table
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT UNIQUE NOT NULL,
                started_at REAL NOT NULL,
                ended_at REAL,
                context_summary TEXT
            )
        """)
        
        # Facts/knowledge table (for learned information)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                fact TEXT NOT NULL,
                confidence REAL DEFAULT 1.0,
                source TEXT,
                timestamp REAL NOT NULL
            )
        """)
        
        # Commands executed
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS command_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                timestamp REAL NOT NULL,
                command TEXT NOT NULL,
                params TEXT,
                result TEXT,
                success INTEGER NOT NULL
            )
        """)
        
        self._conn.commit()
        logger.info("Context memory initialized")
    
    async def add_message(self, role: str, content: str, session_id: str = None, 
                          intent: str = None, metadata: Dict = None):
        """Add a message to conversation history."""
        async with self._lock:
            session_id = session_id or self._get_current_session()
            self._conn.execute(
                """INSERT INTO conversations (session_id, timestamp, role, content, intent, metadata)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (session_id, time.time(), role, content, intent, 
                 json.dumps(metadata) if metadata else None)
            )
            self._conn.commit()
    
    async def get_conversation_history(self, session_id: str = None, 
                                        limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent conversation history."""
        async with self._lock:
            session_id = session_id or self._get_current_session()
            cursor = self._conn.execute(
                """SELECT timestamp, role, content, intent, metadata 
                   FROM conversations 
                   WHERE session_id = ?
                   ORDER BY timestamp DESC LIMIT ?""",
                (session_id, limit)
            )
            rows = cursor.fetchall()
            
            return [
                {
                    "timestamp": row["timestamp"],
                    "role": row["role"],
                    "content": row["content"],
                    "intent": row["intent"],
                    "metadata": json.loads(row["metadata"]) if row["metadata"] else None
                }
                for row in reversed(rows)
            ]
    
    async def get_context_summary(self, session_id: str = None) -> str:
        """Get a summary of current context."""
        history = await self.get_conversation_history(session_id, limit=20)
        if not history:
            return ""
        
        # Build context string
        context_lines = []
        for msg in history:
            role = "User" if msg["role"] == "user" else "Sara"
            context_lines.append(f"{role}: {msg['content']}")
        
        return "\n".join(context_lines)
    
    async def set_preference(self, key: str, value: Any):
        """Store user preference."""
        async with self._lock:
            self._conn.execute(
                """INSERT OR REPLACE INTO user_preferences (key, value, updated_at)
                   VALUES (?, ?, ?)""",
                (key, json.dumps(value), time.time())
            )
            self._conn.commit()
            
            await event_bus.emit("preference_changed", {"key": key, "value": value})
    
    async def get_preference(self, key: str, default: Any = None) -> Any:
        """Get user preference."""
        async with self._lock:
            cursor = self._conn.execute(
                "SELECT value FROM user_preferences WHERE key = ?",
                (key,)
            )
            row = cursor.fetchone()
            if row:
                return json.loads(row["value"])
            return default
    
    async def add_fact(self, category: str, fact: str, confidence: float = 1.0, 
                       source: str = None):
        """Add a learned fact."""
        async with self._lock:
            self._conn.execute(
                """INSERT INTO facts (category, fact, confidence, source, timestamp)
                   VALUES (?, ?, ?, ?, ?)""",
                (category, fact, confidence, source, time.time())
            )
            self._conn.commit()
    
    async def query_facts(self, category: str = None, query: str = None, 
                          limit: int = 10) -> List[Dict[str, Any]]:
        """Query learned facts."""
        async with self._lock:
            if category and query:
                cursor = self._conn.execute(
                    """SELECT * FROM facts 
                       WHERE category = ? AND fact LIKE ?
                       ORDER BY confidence DESC, timestamp DESC LIMIT ?""",
                    (category, f"%{query}%", limit)
                )
            elif category:
                cursor = self._conn.execute(
                    """SELECT * FROM facts 
                       WHERE category = ?
                       ORDER BY confidence DESC, timestamp DESC LIMIT ?""",
                    (category, limit)
                )
            else:
                cursor = self._conn.execute(
                    """SELECT * FROM facts 
                       ORDER BY confidence DESC, timestamp DESC LIMIT ?""",
                    (limit,)
                )
            
            return [
                {
                    "id": row["id"],
                    "category": row["category"],
                    "fact": row["fact"],
                    "confidence": row["confidence"],
                    "source": row["source"],
                    "timestamp": row["timestamp"]
                }
                for row in cursor.fetchall()
            ]
    
    async def log_command(self, command: str, params: Dict = None, 
                          result: str = None, success: bool = True):
        """Log executed command."""
        async with self._lock:
            self._conn.execute(
                """INSERT INTO command_history (session_id, timestamp, command, params, result, success)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (self._get_current_session(), time.time(), command,
                 json.dumps(params) if params else None, result, 1 if success else 0)
            )
            self._conn.commit()
    
    async def get_command_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent command history."""
        async with self._lock:
            cursor = self._conn.execute(
                """SELECT * FROM command_history 
                   ORDER BY timestamp DESC LIMIT ?""",
                (limit,)
            )
            return [
                {
                    "timestamp": row["timestamp"],
                    "command": row["command"],
                    "params": json.loads(row["params"]) if row["params"] else None,
                    "result": row["result"],
                    "success": bool(row["success"])
                }
                for row in cursor.fetchall()
            ]
    
    async def start_session(self) -> str:
        """Start a new session."""
        session_id = f"session_{int(time.time())}_{id(asyncio.current_task())}"
        async with self._lock:
            self._conn.execute(
                """INSERT INTO sessions (session_id, started_at)
                   VALUES (?, ?)""",
                (session_id, time.time())
            )
            self._conn.commit()
        
        await event_bus.emit("session_started", session_id)
        return session_id
    
    async def end_session(self, session_id: str = None):
        """End current session."""
        session_id = session_id or self._get_current_session()
        async with self._lock:
            # Generate summary
            history = await self.get_conversation_history(session_id)
            summary = f"Session with {len(history)} messages"
            
            self._conn.execute(
                """UPDATE sessions SET ended_at = ?, context_summary = ?
                   WHERE session_id = ?""",
                (time.time(), summary, session_id)
            )
            self._conn.commit()
        
        await event_bus.emit("session_ended", session_id)
    
    async def clear_conversation(self, session_id: str = None):
        """Clear conversation history."""
        session_id = session_id or self._get_current_session()
        async with self._lock:
            self._conn.execute(
                "DELETE FROM conversations WHERE session_id = ?",
                (session_id,)
            )
            self._conn.commit()
        
        await event_bus.emit("conversation_cleared", session_id)
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get memory statistics."""
        async with self._lock:
            stats = {}
            for table in ["conversations", "user_preferences", "sessions", "facts", "command_history"]:
                cursor = self._conn.execute(f"SELECT COUNT(*) FROM {table}")
                stats[table] = cursor.fetchone()[0]
            return stats
    
    def _get_current_session(self) -> str:
        """Get or create current session ID."""
        # This would be managed by the main orchestrator
        return "default_session"
    
    def close(self):
        """Close database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
