import asyncio
import io
import json
import logging
import os
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from core import SaraConfig, event_bus, metrics

logger = logging.getLogger("sara.speech")

class WakeWordEngine:
    """Porcupine-based wake word detection."""
    
    def __init__(self, config: SaraConfig):
        self.config = config
        self.wake_word = config.wake_word_model
        self._porcupine = None
        self._running = False
        self._callbacks: list[Callable] = []
    
    def initialize(self):
        """Initialize Porcupine wake word engine."""
        try:
            import pvporcupine
            
            access_key = os.environ.get("PICOVOICE_ACCESS_KEY", "")
            
            # Use built-in keywords if no access key
            if not access_key:
                keyword_paths = pvporcupine.KEYWORD_PATHS("hey computer")
                self._porcupine = pvporcupine.create(keyword_paths=[keyword_paths])
            else:
                # Custom wake word
                model_path = self.config.models_dir / f"{self.wake_word}.ppn"
                if model_path.exists():
                    self._porcupine = pvporcupine.create(
                        access_key=access_key,
                        keyword_paths=[str(model_path)]
                    )
                else:
                    # Fallback to built-in
                    keyword_paths = pvporcupine.KEYWORD_PATHS("hey computer")
                    self._porcupine = pvporcupine.create(keyword_paths=[keyword_paths])
            
            logger.info("Wake word engine initialized")
            return True
        except ImportError:
            logger.warning("pvporcupine not available, using fallback")
            return False
        except Exception as e:
            logger.error(f"Wake word init failed: {e}")
            return False
    
    def on_wake_word(self, callback: Callable):
        """Register wake word callback."""
        self._callbacks.append(callback)
    
    async def start_listening(self):
        """Start continuous wake word listening."""
        self._running = True
        
        if not self._porcupine:
            logger.warning("Porcupine not available, using energy-based fallback")
            await self._fallback_listening()
            return
        
        try:
            import sounddevice as sd
            
            frame_length = self._porcupine.frame_length
            sample_rate = self._porcupine.sample_rate
            
            def audio_callback(indata, frames, time_info, status):
                if status:
                    logger.warning(f"Audio status: {status}")
                
                pcm = np.frombuffer(indata, dtype=np.int16)
                
                # Process in chunks of frame_length
                for i in range(0, len(pcm) - frame_length + 1, frame_length):
                    chunk = pcm[i:i + frame_length]
                    keyword_index = self._porcupine.process(chunk)
                    
                    if keyword_index >= 0:
                        logger.info("Wake word detected!")
                        for cb in self._callbacks:
                            asyncio.create_task(cb()) if asyncio.iscoroutinefunction(cb) else cb()
            
            with sd.RawInputStream(
                samplerate=sample_rate,
                blocksize=frame_length,
                dtype='int16',
                channels=1,
                callback=audio_callback
            ):
                while self._running:
                    await asyncio.sleep(0.1)
                    
        except ImportError:
            logger.warning("sounddevice not available, using fallback")
            await self._fallback_listening()
        except Exception as e:
            logger.error(f"Wake word listening error: {e}")
    
    async def _fallback_listening(self):
        """Energy-based fallback for wake word."""
        logger.info("Starting energy-based fallback listening")
        
        while self._running:
            try:
                # Simple energy detection via arecord
                proc = await asyncio.create_subprocess_exec(
                    "arecord", "-d", "2", "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "raw", "-",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL
                )
                
                data = await proc.stdout.read()
                await proc.wait()
                
                if data:
                    audio = np.frombuffer(data, dtype=np.int16)
                    energy = np.abs(audio).mean()
                    
                    if energy > 500:  # Threshold
                        logger.info("High energy detected (fallback wake)")
                        for cb in self._callbacks:
                            if asyncio.iscoroutinefunction(cb):
                                asyncio.create_task(cb())
                            else:
                                cb()
                
                await asyncio.sleep(0.5)
                
            except Exception as e:
                logger.error(f"Fallback listening error: {e}")
                await asyncio.sleep(1)
    
    def stop(self):
        """Stop listening."""
        self._running = False
        if self._porcupine:
            self._porcupine.delete()
            self._porcupine = None

class STTEngine:
    """whisper.cpp-based speech-to-text."""
    
    def __init__(self, config: SaraConfig):
        self.config = config
        self.model_path = config.models_dir / f"ggml-{config.stt_model}.bin"
        self.whisper_path = "/usr/local/bin/whisper-cli"  # whisper.cpp CLI
    
    async def transcribe(self, audio_data: bytes) -> str:
        """Transcribe audio to text."""
        start_time = time.time()
        
        # Write audio to temp file
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            # Convert raw audio to WAV
            with wave.open(f, 'wb') as wav:
                wav.setnchannels(self.config.channels)
                wav.setsampwidth(2)  # 16-bit
                wav.setframerate(self.config.sample_rate)
                wav.writeframes(audio_data)
            temp_path = f.name
        
        try:
            # Run whisper.cpp
            if Path(self.whisper_path).exists():
                proc = await asyncio.create_subprocess_exec(
                    self.whisper_path,
                    "-m", str(self.model_path),
                    "-f", temp_path,
                    "-l", "en",
                    "--no-timestamps",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL
                )
                
                stdout, _ = await proc.communicate()
                text = stdout.decode().strip()
            else:
                # Fallback: use Python whisper binding or speech_recognition
                text = await self._python_whisper_transcribe(temp_path)
            
            await metrics.record("stt_latency", time.time() - start_time)
            await event_bus.emit("stt_result", text)
            
            return text
            
        except Exception as e:
            logger.error(f"STT failed: {e}")
            await event_bus.emit("stt_error", str(e))
            return ""
        finally:
            os.unlink(temp_path)
    
    async def _python_whisper_transcribe(self, audio_path: str) -> str:
        """Fallback using faster-whisper or openai-whisper."""
        try:
            import whisper
            model = whisper.load_model(self.config.stt_model)
            result = model.transcribe(audio_path, language="en", fp16=False)
            return result.get("text", "").strip()
        except ImportError:
            logger.error("No whisper implementation available")
            return ""
    
    async def transcribe_stream(self, stream_callback: Callable[[str], None]):
        """Stream transcription from microphone."""
        try:
            import sounddevice as sd
            
            buffer = []
            silence_frames = 0
            max_silence = 30  # ~1 second at 30ms chunks
            
            def audio_callback(indata, frames, time_info, status):
                nonlocal silence_frames
                
                pcm = np.frombuffer(indata, dtype=np.int16)
                energy = np.abs(pcm).mean()
                
                if energy > 100:  # Speech threshold
                    buffer.append(pcm.tobytes())
                    silence_frames = 0
                else:
                    silence_frames += 1
                    if buffer:
                        buffer.append(pcm.tobytes())
                
                if silence_frames > max_silence and buffer:
                    # Process accumulated audio
                    audio_data = b''.join(buffer)
                    buffer.clear()
                    asyncio.create_task(self._process_audio_chunk(audio_data, stream_callback))
            
            with sd.RawInputStream(
                samplerate=self.config.sample_rate,
                blocksize=int(self.config.sample_rate * self.config.chunk_duration_ms / 1000),
                dtype='int16',
                channels=self.config.channels,
                callback=audio_callback
            ):
                while True:
                    await asyncio.sleep(0.1)
                    
        except ImportError:
            logger.error("sounddevice not available for streaming")
    
    async def _process_audio_chunk(self, audio_data: bytes, callback: Callable[[str], None]):
        """Process a chunk of audio."""
        text = await self.transcribe(audio_data)
        if text:
            callback(text)

class TTSEngine:
    """Piper TTS for text-to-speech."""
    
    def __init__(self, config: SaraConfig):
        self.config = config
        self.voice_model = config.models_dir / f"{config.tts_voice}.onnx"
        self.voice_config = config.models_dir / f"{config.tts_voice}.onnx.json"
        self.piper_path = "/usr/local/bin/piper"  # piper-tts executable
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._running = False
        self._speaking = False
    
    def initialize(self):
        """Verify TTS models are available."""
        if not self.voice_model.exists():
            logger.warning(f"TTS model not found: {self.voice_model}")
            return False
        logger.info("TTS engine initialized")
        return True
    
    async def speak(self, text: str):
        """Add text to speech queue."""
        await self._queue.put(text)
        if not self._speaking:
            asyncio.create_task(self._process_queue())
    
    async def speak_immediate(self, text: str):
        """Speak immediately, interrupting current speech."""
        # Clear queue
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        
        await self._queue.put(text)
        if not self._speaking:
            asyncio.create_task(self._process_queue())
    
    async def _process_queue(self):
        """Process speech queue."""
        self._speaking = True
        await event_bus.emit("tts_started", None)
        
        while not self._queue.empty():
            text = await self._queue.get()
            await self._synthesize(text)
        
        self._speaking = False
        await event_bus.emit("tts_finished", None)
    
    async def _synthesize(self, text: str):
        """Synthesize and play text."""
        start_time = time.time()
        
        try:
            if Path(self.piper_path).exists():
                # Use piper CLI
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                    output_path = f.name
                
                proc = await asyncio.create_subprocess_exec(
                    self.piper_path,
                    "--model", str(self.voice_model),
                    "--config", str(self.voice_config) if self.voice_config.exists() else "",
                    "--output_file", output_path,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE
                )
                
                await proc.communicate(text.encode())
                
                if proc.returncode == 0:
                    await self._play_audio(output_path)
                
                os.unlink(output_path)
            else:
                # Fallback to Python piper-tts or pyttsx3
                await self._python_tts(text)
            
            await metrics.record("tts_latency", time.time() - start_time)
            await event_bus.emit("tts_spoke", text)
            
        except Exception as e:
            logger.error(f"TTS failed: {e}")
            await event_bus.emit("tts_error", str(e))
    
    async def _play_audio(self, path: str):
        """Play audio file."""
        proc = await asyncio.create_subprocess_exec(
            "aplay", "-q", path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )
        await proc.wait()
    
    async def _python_tts(self, text: str):
        """Fallback Python TTS."""
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.say(text)
            engine.runAndWait()
        except ImportError:
            # Last resort: write to stdout
            print(f"[TTS] {text}")
    
    def stop(self):
        """Stop speaking."""
        self._speaking = False

import time
