import asyncio
import json
import logging
import subprocess
import time
from pathlib import Path
from typing import AsyncIterator, Dict, List, Optional, Union

import aiohttp

from core import SaraConfig, event_bus, metrics

logger = logging.getLogger("sara.ai")

class OllamaEngine:
    """Local LLM inference using Ollama."""
    
    def __init__(self, config: SaraConfig):
        self.config = config
        self.base_url = "http://localhost:11434"
        self.current_model = config.primary_llm
        self.context_window: List[Dict[str, str]] = []
        self.max_context = config.max_context_length
        self._available = False
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def initialize(self):
        """Start Ollama and verify models."""
        self._session = aiohttp.ClientSession()
        
        # Start ollama serve if not running
        try:
            async with self._session.get(f"{self.base_url}/api/tags") as resp:
                if resp.status == 200:
                    self._available = True
                    logger.info("Ollama is running")
                else:
                    await self._start_ollama()
        except aiohttp.ClientError:
            await self._start_ollama()
        
        # Pull models if needed
        await self._ensure_model(self.config.primary_llm)
        await self._ensure_model(self.config.secondary_llm)
    
    async def _start_ollama(self):
        """Start Ollama server."""
        logger.info("Starting Ollama server...")
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
        
        # Wait for startup
        for _ in range(30):
            try:
                async with self._session.get(f"{self.base_url}/api/tags") as resp:
                    if resp.status == 200:
                        self._available = True
                        logger.info("Ollama started successfully")
                        return
            except:
                pass
            await asyncio.sleep(1)
        
        raise RuntimeError("Failed to start Ollama")
    
    async def _ensure_model(self, model_name: str):
        """Ensure model is available locally."""
        logger.info(f"Checking model: {model_name}")
        try:
            async with self._session.post(
                f"{self.base_url}/api/pull",
                json={"name": model_name, "stream": False}
            ) as resp:
                if resp.status == 200:
                    logger.info(f"Model {model_name} ready")
        except Exception as e:
            logger.warning(f"Model check failed for {model_name}: {e}")
    
    async def generate(
        self, 
        prompt: str, 
        system_prompt: Optional[str] = None,
        stream: bool = False,
        temperature: float = 0.7
    ) -> Union[str, AsyncIterator[str]]:
        """Generate text from LLM."""
        if not self._available:
            raise RuntimeError("Ollama not available")
        
        start_time = time.time()
        
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        # Add context window
        messages.extend(self.context_window[-10:])  # Last 10 exchanges
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.current_model,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": temperature,
                "num_ctx": self.max_context,
            }
        }
        
        try:
            if stream:
                return self._stream_generate(payload)
            else:
                async with self._session.post(
                    f"{self.base_url}/api/chat",
                    json=payload
                ) as resp:
                    data = await resp.json()
                    response = data.get("message", {}).get("content", "")
                    
                    # Update context
                    self.context_window.append({"role": "user", "content": prompt})
                    self.context_window.append({"role": "assistant", "content": response})
                    
                    # Trim context
                    while len(json.dumps(self.context_window)) > self.max_context * 2:
                        self.context_window.pop(0)
                    
                    await metrics.record("llm_latency", time.time() - start_time)
                    await event_bus.emit("llm_response", {"prompt": prompt, "response": response})
                    return response
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            await event_bus.emit("llm_error", str(e))
            raise
    
    async def _stream_generate(self, payload: dict) -> AsyncIterator[str]:
        """Stream LLM response."""
        async with self._session.post(
            f"{self.base_url}/api/chat",
            json=payload
        ) as resp:
            async for line in resp.content:
                if line:
                    try:
                        data = json.loads(line)
                        chunk = data.get("message", {}).get("content", "")
                        if chunk:
                            yield chunk
                    except json.JSONDecodeError:
                        pass
    
    async def switch_model(self, model_name: str):
        """Switch active LLM."""
        if model_name in [self.config.primary_llm, self.config.secondary_llm]:
            self.current_model = model_name
            await event_bus.emit("model_switched", model_name)
            logger.info(f"Switched to model: {model_name}")
        else:
            raise ValueError(f"Unknown model: {model_name}")
    
    async def clear_context(self):
        """Clear conversation context."""
        self.context_window.clear()
        await event_bus.emit("context_cleared", None)
    
    async def shutdown(self):
        """Cleanup resources."""
        if self._session:
            await self._session.close()

class IntentDetector:
    """Detects user intent from natural language."""
    
    INTENT_PATTERNS = {
        "system_shutdown": [
            "shutdown", "turn off", "power off", "shut down the computer",
            "power down", "turn off the system"
        ],
        "system_reboot": [
            "reboot", "restart", "restart the computer", "reboot system"
        ],
        "system_sleep": [
            "sleep", "suspend", "hibernate", "go to sleep"
        ],
        "volume_control": [
            "volume", "mute", "unmute", "louder", "quieter", "turn up", "turn down"
        ],
        "brightness_control": [
            "brightness", "dim", "brighten", "screen brightness", "display brightness"
        ],
        "app_control": [
            "open", "launch", "start", "run", "close", "quit", "kill"
        ],
        "file_operation": [
            "create file", "delete file", "move file", "copy file", "list files",
            "find file", "search file", "show files"
        ],
        "network_control": [
            "wifi", "bluetooth", "network", "connect", "disconnect", "internet"
        ],
        "time_query": [
            "what time", "what date", "current time", "what day", "today's date"
        ],
        "system_status": [
            "cpu usage", "memory", "ram", "disk space", "system status", "how is the system"
        ],
        "conversation": [
            "hello", "hi", "hey", "how are you", "what can you do", "who are you"
        ],
    }
    
    def __init__(self, llm_engine: OllamaEngine):
        self.llm = llm_engine
    
    async def detect(self, text: str) -> Dict[str, any]:
        """Detect intent from user text."""
        text_lower = text.lower()
        
        # Rule-based detection
        for intent, patterns in self.INTENT_PATTERNS.items():
            for pattern in patterns:
                if pattern in text_lower:
                    return {
                        "intent": intent,
                        "confidence": 0.9,
                        "method": "rule",
                        "raw_text": text,
                        "extracted_params": self._extract_params(intent, text_lower)
                    }
        
        # LLM-based fallback
        return await self._llm_detect(text)
    
    def _extract_params(self, intent: str, text: str) -> Dict[str, any]:
        """Extract parameters from intent text."""
        params = {}
        
        if intent == "volume_control":
            if "mute" in text:
                params["action"] = "mute"
            elif "unmute" in text:
                params["action"] = "unmute"
            elif "up" in text or "louder" in text or "increase" in text:
                params["action"] = "increase"
                params["amount"] = self._extract_number(text, 10)
            elif "down" in text or "quieter" in text or "decrease" in text:
                params["action"] = "decrease"
                params["amount"] = self._extract_number(text, 10)
            else:
                # Try to extract percentage
                params["level"] = self._extract_number(text, 50)
        
        elif intent == "brightness_control":
            if "up" in text or "increase" in text or "brighten" in text:
                params["action"] = "increase"
                params["amount"] = self._extract_number(text, 10)
            elif "down" in text or "decrease" in text or "dim" in text:
                params["action"] = "decrease"
                params["amount"] = self._extract_number(text, 10)
            else:
                params["level"] = self._extract_number(text, 50)
        
        elif intent == "app_control":
            if "open" in text or "launch" in text or "start" in text or "run" in text:
                params["action"] = "open"
            else:
                params["action"] = "close"
            
            # Extract app name
            words = text.split()
            for i, word in enumerate(words):
                if word in ["open", "launch", "start", "run", "close", "quit", "kill"]:
                    if i + 1 < len(words):
                        params["app"] = words[i + 1]
                        break
        
        elif intent in ["system_shutdown", "system_reboot", "system_sleep"]:
            params["delay"] = self._extract_number(text, 0)
        
        return params
    
    def _extract_number(self, text: str, default: int) -> int:
        """Extract number from text."""
        import re
        numbers = re.findall(r'\d+', text)
        if numbers:
            return int(numbers[0])
        words = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "ten": 10, "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100
        }
        for word, num in words.items():
            if word in text:
                return num
        return default
    
    async def _llm_detect(self, text: str) -> Dict[str, any]:
        """Use LLM for intent detection."""
        system_prompt = """You are an intent classifier. Classify user input into exactly one of these intents:
        system_shutdown, system_reboot, system_sleep, volume_control, brightness_control, 
        app_control, file_operation, network_control, time_query, system_status, conversation, unknown.
        
        Respond ONLY with a JSON object in this exact format:
        {"intent": "intent_name", "confidence": 0.95, "params": {}}
        """
        
        try:
            response = await self.llm.generate(
                f"Classify: '{text}'",
                system_prompt=system_prompt,
                temperature=0.1
            )
            result = json.loads(response.strip())
            return {
                "intent": result.get("intent", "unknown"),
                "confidence": result.get("confidence", 0.5),
                "method": "llm",
                "raw_text": text,
                "extracted_params": result.get("params", {})
            }
        except:
            return {
                "intent": "unknown",
                "confidence": 0.0,
                "method": "fallback",
                "raw_text": text,
                "extracted_params": {}
            }
