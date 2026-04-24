"""
sara_core/nlp/intent_engine.py
───────────────────────────────
NLP layer: classifies user speech into structured intents.

Supports three backends:
  1. local_llm  — Ollama (Mistral / Llama3) for full LLM reasoning
  2. openai     — OpenAI API fallback
  3. rule_based — Zero-dependency regex matcher for offline/low-resource use
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger("sara_os.nlp")


# ── Data Structures ────────────────────────────────────────

@dataclass
class Intent:
    name: str
    confidence: float
    entities: dict = field(default_factory=dict)
    raw_text: str = ""


# ── Intent Engine ──────────────────────────────────────────

class IntentEngine:
    """
    Converts raw speech text → structured Intent object.
    """

    def __init__(self, config: dict):
        cfg = self.cfg = config.get("nlp", {})
        self.engine    = cfg.get("engine", "rule_based")
        self.ollama_url   = cfg.get("ollama_url", "http://localhost:11434")
        self.ollama_model = cfg.get("ollama_model", "mistral")
        self.threshold    = cfg.get("confidence_threshold", 0.65)
        self._rule_engine = RuleBasedClassifier()

    # ── Public API ─────────────────────────────────────────

    async def parse(self, text: str) -> Intent:
        """Return the best Intent for given text."""
        text = text.strip().lower()
        if not text:
            return Intent(name="unknown", confidence=0.0, raw_text=text)

        if self.engine == "local_llm":
            intent = await self._ollama_parse(text)
        elif self.engine == "openai":
            intent = await self._openai_parse(text)
        else:
            intent = self._rule_engine.classify(text)

        # Fallback to rule-based if confidence too low
        if intent.confidence < self.threshold:
            rule_intent = self._rule_engine.classify(text)
            if rule_intent.confidence >= self.threshold:
                intent = rule_intent

        intent.raw_text = text
        log.info(f"🧠 Intent: {intent.name} ({intent.confidence:.2f}) | {intent.entities}")
        return intent

    # ── Ollama (Local LLM) ─────────────────────────────────

    async def _ollama_parse(self, text: str) -> Intent:
        try:
            import aiohttp
            prompt = self._build_llm_prompt(text)
            async with aiohttp.ClientSession() as session:
                payload = {
                    "model": self.ollama_model,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json",
                }
                async with session.post(
                    f"{self.ollama_url}/api/generate",
                    json=payload, timeout=aiohttp.ClientTimeout(total=8),
                ) as resp:
                    data = await resp.json()
                    return self._parse_llm_response(data.get("response", ""), text)
        except Exception as e:
            log.warning(f"Ollama failed ({e}), using rule-based.")
            return self._rule_engine.classify(text)

    async def _openai_parse(self, text: str) -> Intent:
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=self.cfg.get("openai_api_key"))
            prompt = self._build_llm_prompt(text)
            response = await client.chat.completions.create(
                model=self.cfg.get("openai_model", "gpt-3.5-turbo"),
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
            )
            content = response.choices[0].message.content
            return self._parse_llm_response(content, text)
        except Exception as e:
            log.warning(f"OpenAI failed ({e}), using rule-based.")
            return self._rule_engine.classify(text)

    def _build_llm_prompt(self, text: str) -> str:
        return f"""You are an intent classifier for Sara OS, an AI voice assistant.

Given the user's voice command, respond ONLY with a JSON object:
{{
  "intent": "<intent_name>",
  "confidence": <0.0–1.0>,
  "entities": {{}}
}}

Available intents:
open_app, close_app, search_web, play_music, stop_music,
system_shutdown, system_restart, system_sleep,
set_volume, get_volume, set_brightness,
file_create, file_delete, file_search, file_open,
send_email, read_email, send_whatsapp,
get_time, get_date, set_alarm, set_reminder,
get_weather, tell_joke, chitchat, help,
unknown

Entities to extract (if present):
- app_name: name of application
- query: search query or message body
- target: file name, contact name, etc.
- value: numeric value (volume %, brightness %)
- time: time string

User command: "{text}"
"""

    def _parse_llm_response(self, response: str, original: str) -> Intent:
        try:
            cleaned = re.sub(r"```(?:json)?", "", response).strip().strip("`")
            data = json.loads(cleaned)
            return Intent(
                name=data.get("intent", "unknown"),
                confidence=float(data.get("confidence", 0.7)),
                entities=data.get("entities", {}),
            )
        except Exception:
            return self._rule_engine.classify(original)


# ── Rule-Based Classifier ──────────────────────────────────

class RuleBasedClassifier:
    """
    Offline regex-based intent classifier.
    Fast, zero-dependency, handles most common commands.
    """

    RULES: list[tuple[str, str, dict]] = [
        # (regex_pattern, intent_name, entity_extractor_hint)
        (r"\b(open|launch|start)\s+(?P<app_name>\w[\w\s]*)",    "open_app",       {}),
        (r"\b(close|quit|exit)\s+(?P<app_name>\w[\w\s]*)",      "close_app",      {}),
        (r"\b(search|google|find|look up)\s+(?P<query>.+)",      "search_web",     {}),
        (r"\b(play|start music|music on)\b",                     "play_music",     {}),
        (r"\b(stop|pause|mute)\s*(music|song|audio)?\b",         "stop_music",     {}),
        (r"\b(shutdown|shut down|power off|turn off)\b",         "system_shutdown",{}),
        (r"\b(restart|reboot)\b",                                "system_restart", {}),
        (r"\b(sleep|suspend)\b",                                 "system_sleep",   {}),
        (r"\bvolume\s*(up|down|set|to)?\s*(?P<value>\d+)?",      "set_volume",     {}),
        (r"\bbrightness\s*(up|down|set|to)?\s*(?P<value>\d+)?",  "set_brightness", {}),
        (r"\b(create|new|make)\s+(file|folder)\s+(?P<target>.+)","file_create",    {}),
        (r"\b(delete|remove)\s+(?P<target>.+)\s+file\b",        "file_delete",    {}),
        (r"\b(find|search|locate)\s+(?P<target>.+)\s+file\b",   "file_search",    {}),
        (r"\bopen\s+file\s+(?P<target>.+)",                      "file_open",      {}),
        (r"\b(send email|email)\s+(to\s+)?(?P<target>.+)\s+about\s+(?P<query>.+)", "send_email", {}),
        (r"\b(what('?s| is) the time|current time)\b",           "get_time",       {}),
        (r"\b(what('?s| is) the date|today('?s| is))\b",         "get_date",       {}),
        (r"\bset (an )?alarm\s*(for|at)?\s*(?P<time>[\d: apm]+)","set_alarm",      {}),
        (r"\bweather\b",                                         "get_weather",    {}),
        (r"\b(joke|make me laugh|funny)\b",                      "tell_joke",      {}),
        (r"\b(help|what can you do|commands)\b",                 "help",           {}),
        (r"\b(hi|hello|hey|good (morning|evening|afternoon))\b", "chitchat",       {}),
    ]

    def classify(self, text: str) -> Intent:
        text_lower = text.lower()
        for pattern, intent_name, _ in self.RULES:
            m = re.search(pattern, text_lower)
            if m:
                entities = {
                    k: v for k, v in m.groupdict().items() if v is not None
                }
                return Intent(
                    name=intent_name,
                    confidence=0.85,
                    entities=entities,
                )
        return Intent(name="unknown", confidence=0.3)
