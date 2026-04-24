"""
╔══════════════════════════════════════════════════════════╗
║                    SARA OS — MAIN ENTRY                  ║
║         Voice-First AI Operating System by Selva         ║
╚══════════════════════════════════════════════════════════╝
"""

import asyncio
import logging
import signal
import sys
from pathlib import Path

# Ensure project root is in path
sys.path.insert(0, str(Path(__file__).parent))

from sara_core.wake_word.detector import WakeWordDetector
from sara_core.stt.whisper_stt import WhisperSTT
from sara_core.nlp.intent_engine import IntentEngine
from sara_core.tts.sara_tts import SaraTTS
from sara_core.executor.task_executor import TaskExecutor
from sara_core.memory.context_memory import ContextMemory
from sara_core.plugins.plugin_manager import PluginManager
from interface.voice_interface import VoiceInterface
from config.loader import load_config

# ── Logging Setup ─────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("/var/log/sara_os.log", mode="a"),
    ],
)
log = logging.getLogger("sara_os.main")


class SaraOS:
    """
    Core orchestrator for Sara OS.
    Wires all subsystems together and runs the main event loop.
    """

    def __init__(self):
        log.info("🚀 Initialising Sara OS...")
        self.config = load_config()
        self._running = False

        # Initialise subsystems
        self.memory   = ContextMemory(self.config)
        self.stt      = WhisperSTT(self.config)
        self.tts      = SaraTTS(self.config)
        self.nlp      = IntentEngine(self.config)
        self.executor = TaskExecutor(self.config)
        self.plugins  = PluginManager(self.config)
        self.wake     = WakeWordDetector(self.config, callback=self._on_wake_word)
        self.interface = VoiceInterface(
            stt=self.stt,
            tts=self.tts,
            nlp=self.nlp,
            executor=self.executor,
            memory=self.memory,
            plugins=self.plugins,
        )

        # Load plugins
        self.plugins.load_all()
        log.info(f"✅ {len(self.plugins.registry)} plugin(s) loaded.")

    # ── Boot Sequence ──────────────────────────────────────

    async def boot(self):
        """Full async boot sequence."""
        self._running = True
        await self.tts.speak_async(
            f"Sara OS online. Hello {self.config.get('user', {}).get('name', 'sir')}. "
            "I'm ready. Say 'Hey Sara' to begin."
        )
        log.info("🎙️  Listening for wake word…")
        await self.wake.start()

    async def shutdown(self, *_):
        """Graceful shutdown."""
        log.info("⏹  Shutting down Sara OS…")
        self._running = False
        await self.tts.speak_async("Goodbye, sir. Shutting down Sara OS.")
        await self.wake.stop()
        await self.stt.cleanup()

    # ── Wake Word Callback ─────────────────────────────────

    async def _on_wake_word(self):
        """Triggered when 'Hey Sara' is detected."""
        log.info("🔔 Wake word detected.")
        await self.tts.speak_async("Yes?")
        await self.interface.listen_and_respond()


# ── Entry Point ────────────────────────────────────────────

def main():
    sara = SaraOS()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # Graceful shutdown on SIGINT / SIGTERM
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, lambda: asyncio.ensure_future(sara.shutdown()))

    try:
        loop.run_until_complete(sara.boot())
        loop.run_forever()
    finally:
        loop.close()
        log.info("Sara OS terminated.")


if __name__ == "__main__":
    main()
