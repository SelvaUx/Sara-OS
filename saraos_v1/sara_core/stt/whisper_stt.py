"""
sara_core/stt/whisper_stt.py
─────────────────────────────
Speech-to-Text using OpenAI Whisper (local) with Vosk fallback.
Supports both file-based and real-time microphone input.
"""

import asyncio
import logging
import io
import tempfile
import wave
from pathlib import Path

log = logging.getLogger("sara_os.stt")

# Silence threshold constants
SILENCE_THRESHOLD    = 500    # RMS energy below this = silence
SILENCE_DURATION_SEC = 1.5    # Stop recording after N sec of silence
SAMPLE_RATE          = 16_000
CHANNELS             = 1
CHUNK                = 1024


class WhisperSTT:
    """
    Listens to microphone until silence, then transcribes with Whisper.

    Usage:
        stt = WhisperSTT(config)
        text = await stt.listen()
    """

    def __init__(self, config: dict):
        cfg = config.get("stt", {})
        self.engine       = cfg.get("engine", "whisper")
        self.model_size   = cfg.get("whisper_model", "base")
        self.language     = cfg.get("language", "en")
        self.vosk_path    = cfg.get("vosk_model_path", "")
        self.timeout      = config.get("performance", {}).get("stt_timeout_sec", 10)
        self._model       = None
        self._load_model()

    # ── Model Loading ──────────────────────────────────────

    def _load_model(self):
        if self.engine == "whisper":
            try:
                import whisper
                log.info(f"⏳ Loading Whisper ({self.model_size})…")
                self._model = whisper.load_model(self.model_size)
                log.info("✅ Whisper model loaded.")
            except ImportError:
                log.warning("openai-whisper not installed — switching to Vosk.")
                self.engine = "vosk"
                self._load_vosk()
        elif self.engine == "vosk":
            self._load_vosk()

    def _load_vosk(self):
        try:
            from vosk import Model, KaldiRecognizer
            self._vosk_model = Model(self.vosk_path)
            log.info("✅ Vosk model loaded.")
        except Exception as e:
            log.error(f"Failed to load Vosk: {e}")
            self._vosk_model = None

    # ── Public API ─────────────────────────────────────────

    async def listen(self) -> str:
        """
        Record from microphone until silence, return transcribed text.
        Runs blocking audio capture in a thread pool to avoid blocking event loop.
        """
        loop = asyncio.get_event_loop()
        audio_data = await loop.run_in_executor(None, self._record_from_mic)
        if audio_data is None:
            return ""
        text = await loop.run_in_executor(None, self._transcribe, audio_data)
        log.info(f"📝 Transcribed: '{text}'")
        return text.strip()

    async def transcribe_file(self, path: str) -> str:
        """Transcribe a WAV/MP3 file (async wrapper)."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._transcribe_file, path)

    async def cleanup(self):
        self._model = None

    # ── Internal Recording ─────────────────────────────────

    def _record_from_mic(self) -> bytes | None:
        """
        Records until SILENCE_DURATION_SEC of silence detected.
        Returns raw PCM bytes (16-bit, 16kHz, mono).
        """
        try:
            import pyaudio
            import audioop

            pa = pyaudio.PyAudio()
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=CHANNELS,
                rate=SAMPLE_RATE,
                input=True,
                frames_per_buffer=CHUNK,
            )

            log.info("🎤 Recording…")
            frames = []
            silent_chunks = 0
            max_silent = int(SAMPLE_RATE / CHUNK * SILENCE_DURATION_SEC)
            max_total   = int(SAMPLE_RATE / CHUNK * self.timeout)
            total_chunks = 0

            while True:
                data = stream.read(CHUNK, exception_on_overflow=False)
                frames.append(data)
                rms = audioop.rms(data, 2)
                if rms < SILENCE_THRESHOLD:
                    silent_chunks += 1
                else:
                    silent_chunks = 0
                total_chunks += 1
                if silent_chunks >= max_silent or total_chunks >= max_total:
                    break

            stream.stop_stream()
            stream.close()
            pa.terminate()
            log.info("✅ Recording complete.")
            return b"".join(frames)

        except Exception as e:
            log.error(f"Microphone error: {e}")
            return None

    # ── Internal Transcription ─────────────────────────────

    def _transcribe(self, pcm_bytes: bytes) -> str:
        """Transcribe raw PCM bytes using loaded engine."""
        # Write to temp WAV file
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            with wave.open(tmp.name, "wb") as wf:
                wf.setnchannels(CHANNELS)
                wf.setsampwidth(2)  # 16-bit
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(pcm_bytes)
            return self._transcribe_file(tmp.name)

    def _transcribe_file(self, path: str) -> str:
        if self.engine == "whisper" and self._model:
            result = self._model.transcribe(path, language=self.language, fp16=False)
            return result.get("text", "")
        elif self.engine == "vosk" and hasattr(self, "_vosk_model"):
            return self._vosk_transcribe_file(path)
        return ""

    def _vosk_transcribe_file(self, path: str) -> str:
        try:
            from vosk import KaldiRecognizer
            import json

            rec = KaldiRecognizer(self._vosk_model, SAMPLE_RATE)
            with wave.open(path, "rb") as wf:
                while True:
                    data = wf.readframes(4000)
                    if not data:
                        break
                    rec.AcceptWaveform(data)
            result = json.loads(rec.FinalResult())
            return result.get("text", "")
        except Exception as e:
            log.error(f"Vosk transcription error: {e}")
            return ""
