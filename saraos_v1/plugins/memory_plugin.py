"""
plugins_sample/memory_plugin.py
────────────────────────────────
Memory Plugin — "Remember that…" / "What do you know about…"
Lets users store and retrieve named facts in Sara's memory.
"""

import re
import logging

from sara_core.plugins.plugin_manager import SaraPlugin
from sara_core.nlp.intent_engine import Intent

log = logging.getLogger("sara_plugin.memory")


class MemoryPlugin(SaraPlugin):
    name = "memory_plugin"
    description = "Stores and recalls user facts ('remember that my city is Chennai')"
    supported_intents = ["remember_fact", "recall_fact", "chitchat"]
    version = "1.0.0"

    REMEMBER_PATTERNS = [
        r"remember\s+(?:that\s+)?(?:my\s+)?(?P<key>\w[\w\s]*?)\s+is\s+(?P<value>.+)",
        r"my\s+(?P<key>\w[\w\s]*?)\s+is\s+(?P<value>.+)",
        r"note\s+(?:that\s+)?(?P<key>\w[\w\s]*?)\s+is\s+(?P<value>.+)",
    ]

    RECALL_PATTERNS = [
        r"what(?:'s| is) my\s+(?P<key>\w[\w\s]*)",
        r"do you (?:know|remember) my\s+(?P<key>\w[\w\s]*)",
    ]

    async def execute(self, intent: Intent, memory) -> str:
        text = intent.raw_text.lower()

        # Check for remember
        for pattern in self.REMEMBER_PATTERNS:
            m = re.search(pattern, text)
            if m:
                key   = m.group("key").strip()
                value = m.group("value").strip()
                memory.remember(key, value)
                return f"Got it. I'll remember your {key} is {value}."

        # Check for recall
        for pattern in self.RECALL_PATTERNS:
            m = re.search(pattern, text)
            if m:
                key = m.group("key").strip()
                val = memory.recall(key)
                if val:
                    return f"Your {key} is {val}."
                return f"I don't have anything stored for '{key}'."

        # Not a memory command — pass through
        return None  # Returning None lets the executor handle it
