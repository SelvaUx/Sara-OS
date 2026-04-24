"""
interface/voice_interface.py
──────────────────────────────
Main conversation loop:
  Listen → Transcribe → Parse → Execute → Respond

Also handles:
  - Multi-turn conversation context
  - Plugin dispatch
  - Fallback LLM chat (when no intent matched)
"""

import asyncio
import logging

log = logging.getLogger("sara_os.interface")


class VoiceInterface:
    """
    Coordinates the full STT → NLP → Execute → TTS pipeline.
    """

    def __init__(self, stt, tts, nlp, executor, memory, plugins):
        self.stt      = stt
        self.tts      = tts
        self.nlp      = nlp
        self.executor = executor
        self.memory   = memory
        self.plugins  = plugins

    # ── Main Pipeline ──────────────────────────────────────

    async def listen_and_respond(self):
        """
        One full turn:
        1. Listen to user speech
        2. Transcribe
        3. Parse intent
        4. Execute or delegate to plugin / LLM
        5. Speak response
        """
        # 1. Listen
        text = await self.stt.listen()
        if not text:
            await self.tts.speak_async("I didn't catch that. Please try again.")
            return

        log.info(f"👂 Heard: '{text}'")
        self.memory.add_message("user", text)

        # 2. Parse intent
        intent = await self.nlp.parse(text)

        # 3. Plugin dispatch (plugins get priority)
        response = await self.plugins.handle(intent, self.memory)

        # 4. Core executor (if no plugin handled it)
        if response is None:
            if intent.name != "unknown":
                response = await self.executor.execute(intent)
            else:
                response = await self._llm_fallback(text)

        # 5. Speak & store
        if response:
            log.info(f"💬 Sara: '{response}'")
            self.memory.add_message("assistant", response)
            await self.tts.speak_async(response)

    # ── LLM Fallback (General Conversation) ───────────────

    async def _llm_fallback(self, user_text: str) -> str:
        """
        When no intent is matched, send the text to the LLM
        for a conversational response with chat history context.
        """
        cfg = self.nlp.cfg
        history = self.memory.get_history_as_string(n=6)

        if cfg.get("engine") == "local_llm":
            return await self._ollama_chat(user_text, history, cfg)
        elif cfg.get("engine") == "openai":
            return await self._openai_chat(user_text, history, cfg)
        return "I'm not sure how to help with that. Could you rephrase?"

    async def _ollama_chat(self, text: str, history: str, cfg: dict) -> str:
        try:
            import aiohttp
            prompt = (
                f"You are Sara, an intelligent AI assistant built into Sara OS.\n"
                f"Be concise, helpful, and friendly.\n\n"
                f"Conversation history:\n{history}\n\nUser: {text}\nSara:"
            )
            async with aiohttp.ClientSession() as s:
                async with s.post(
                    f"{cfg['ollama_url']}/api/generate",
                    json={"model": cfg["ollama_model"], "prompt": prompt, "stream": False},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    data = await resp.json()
                    return data.get("response", "").strip()
        except Exception as e:
            log.warning(f"Ollama chat error: {e}")
            return "Sorry, I'm having trouble thinking right now."

    async def _openai_chat(self, text: str, history: str, cfg: dict) -> str:
        try:
            import openai
            client = openai.AsyncOpenAI(api_key=cfg.get("openai_api_key"))
            messages = [
                {"role": "system", "content": "You are Sara, a concise AI voice assistant."},
            ]
            for m in self.memory.get_history(6):
                messages.append({"role": m["role"], "content": m["content"]})
            messages.append({"role": "user", "content": text})

            resp = await client.chat.completions.create(
                model=cfg.get("openai_model", "gpt-3.5-turbo"),
                messages=messages,
                max_tokens=200,
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            log.warning(f"OpenAI chat error: {e}")
            return "Sorry, I couldn't reach the AI service."
