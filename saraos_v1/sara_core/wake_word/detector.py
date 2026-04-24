"""
sara_core/wake_word/detector.py
───────────────────────────────
Always-on wake-word listener using Porcupine (Picovoice).
Falls back to a simple energy-based keyword spotter for dev/testing.
"""

import asyncio
import logging
import struct
import threading
from typing import Callable, Awaitable

log = logging.getLogger("sara_os.wake_word")


class WakeWordDetector:
    """
    Listens for 'Hey Sara' using Porcupine or a fallback detector.

    Args:
        config:   Full Sara OS config dict.
        callback: Async coroutine called when wake word is detected.
    """

    def __init__(self, config: dict, callback: Callable[[], Awaitable[None]]):
        self.config   = config["wake_word"]
        self.callback = callback
        self._loop    = asyncio.get_event_loop()
        self._stop    = threading.Event()
        self._engine  = self.config.get("engine", "porcupine")
        self._handle  = None   # Porcupine handle
        self._pa      = None   # PyAudio instance
        self._stream  = None

    # ── Public API ─────────────────────────────────────────

    async def start(self):
        """Start the background listening thread."""
        log.info(f"🎙️  Starting wake-word engine: {self._engine}")
        if self._engine == "porcupine":
            self._start_porcupine()
        else:
            self._start_fallback()

    async def stop(self):
        """Stop the detector gracefully."""
        self._stop.set()
        if self._stream:
            self._stream.stop_stream()
            self._stream.close()
        if self._pa:
            self._pa.terminate()
        if self._handle:
            self._handle.delete()
        log.info("⏹  Wake-word detector stopped.")

    # ── Porcupine Engine ───────────────────────────────────

    def _start_porcupine(self):
        try:
            import pvporcupine
            import pyaudio

            access_key = self.config.get("porcupine_access_key", "")
            sensitivity = float(self.config.get("sensitivity", 0.6))

            self._handle = pvporcupine.create(
                access_key=access_key,
                keywords=["hey siri"],        # closest built-in; swap with custom .ppn
                sensitivities=[sensitivity],
            )
            self._pa = pyaudio.PyAudio()
            self._stream = self._pa.open(
                rate=self._handle.sample_rate,
                channels=1,
                format=pyaudio.paInt16,
                input=True,
                frames_per_buffer=self._handle.frame_length,
            )

            thread = threading.Thread(target=self._porcupine_loop, daemon=True)
            thread.start()
            log.info("✅ Porcupine wake-word engine running.")

        except ImportError:
            log.warning("pvporcupine not installed — falling back to dev detector.")
            self._start_fallback()
        except Exception as e:
            log.error(f"Porcupine init error: {e} — using fallback.")
            self._start_fallback()

    def _porcupine_loop(self):
        """Blocking read loop in background thread."""
        while not self._stop.is_set():
            try:
                pcm = self._stream.read(
                    self._handle.frame_length, exception_on_overflow=False
                )
                pcm = struct.unpack_from(
                    "h" * self._handle.frame_length, pcm
                )
                result = self._handle.process(pcm)
                if result >= 0:
                    log.info("🔔 Wake word detected (Porcupine)!")
                    asyncio.run_coroutine_threadsafe(self.callback(), self._loop)
            except Exception as e:
                log.error(f"Porcupine loop error: {e}")
                break

    # ── Fallback (Vosk keyword) ────────────────────────────

    def _start_fallback(self):
        """
        Dev fallback: waits for keyboard input 'sara' in terminal.
        Replace with Vosk keyword spotter for production.
        """
        log.warning(
            "⚠️  Using FALLBACK wake detector — type 'sara' + Enter to trigger."
        )
        thread = threading.Thread(target=self._fallback_loop, daemon=True)
        thread.start()

    def _fallback_loop(self):
        while not self._stop.is_set():
            try:
                user_in = input().strip().lower()
                if user_in in ("sara", "hey sara"):
                    log.info("🔔 Wake word detected (fallback)!")
                    asyncio.run_coroutine_threadsafe(self.callback(), self._loop)
            except (EOFError, KeyboardInterrupt):
                break
