"""
sara_core/tts/sara_tts.py
──────────────────────────
Text-to-Speech engine for Sara OS.

Supports:
  - Coqui TTS (high quality, local)
  - pyttsx3 (lightweight, offline)
  - gTTS   (Google, needs internet)
"""

import asyncio
import logging
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger("sara_os.tts")


class SaraTTS:
    """
    Converts text to spoken audio.

    Usage:
        tts = SaraTTS(config)
        await tts.speak_async("Hello, sir.")
    """

    def __init__(self, config: dict):
        cfg = config.get("tts", {})
        self.engine       = cfg.get("engine", "pyttsx3")
        self.coqui_model  = cfg.get("coqui_model", "tts_models/en/ljspeech/tacotron2-DDC")
        self.speed        = float(cfg.get("voice_speed", 1.0))
        self.volume       = float(cfg.get("volume", 0.9))
        self._tts_obj     = None
        self._coqui       = None
        self._lock        = asyncio.Lock()
        self._init_engine()

    # ── Initialise ─────────────────────────────────────────

    def _init_engine(self):
        if self.engine == "pyttsx3":
            self._init_pyttsx3()
        elif self.engine == "coqui":
            self._init_coqui()
        # gTTS needs no init

    def _init_pyttsx3(self):
        try:
            import pyttsx3
            self._tts_obj = pyttsx3.init()
            self._tts_obj.setProperty("rate", int(200 * self.speed))
            self._tts_obj.setProperty("volume", self.volume)
            log.info("✅ pyttsx3 TTS ready.")
        except Exception as e:
            log.error(f"pyttsx3 init failed: {e}")

    def _init_coqui(self):
        try:
            from TTS.api import TTS
            log.info("⏳ Loading Coqui TTS model…")
            self._coqui = TTS(self.coqui_model, progress_bar=False)
            log.info("✅ Coqui TTS ready.")
        except ImportError:
            log.warning("TTS package not installed — falling back to pyttsx3.")
            self.engine = "pyttsx3"
            self._init_pyttsx3()
        except Exception as e:
            log.error(f"Coqui init failed: {e} — falling back to pyttsx3.")
            self.engine = "pyttsx3"
            self._init_pyttsx3()

    # ── Public API ─────────────────────────────────────────

    async def speak_async(self, text: str):
        """Speak text asynchronously without blocking the event loop."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._speak_sync, text)

    def speak_sync(self, text: str):
        """Blocking speak — use only from non-async contexts."""
        self._speak_sync(text)

    # ── Internal ───────────────────────────────────────────

    def _speak_sync(self, text: str):
        log.info(f"🔊 Speaking: '{text}'")
        try:
            if self.engine == "coqui" and self._coqui:
                self._coqui_speak(text)
            elif self.engine == "gtts":
                self._gtts_speak(text)
            else:
                self._pyttsx3_speak(text)
        except Exception as e:
            log.error(f"TTS error: {e}")

    def _pyttsx3_speak(self, text: str):
        if self._tts_obj:
            self._tts_obj.say(text)
            self._tts_obj.runAndWait()

    def _coqui_speak(self, text: str):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            out_path = f.name
        self._coqui.tts_to_file(text=text, file_path=out_path)
        # Play with aplay (ALSA) or mpg123
        subprocess.run(["aplay", "-q", out_path], check=False)
        Path(out_path).unlink(missing_ok=True)

    def _gtts_speak(self, text: str):
        from gtts import gTTS
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            out_path = f.name
        gTTS(text=text, lang="en", slow=False).save(out_path)
        subprocess.run(["mpg123", "-q", out_path], check=False)
        Path(out_path).unlink(missing_ok=True)
