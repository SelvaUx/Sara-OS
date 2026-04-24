#!/usr/bin/env python3
"""
SaraOS - AI-Powered Operating System
Main orchestrator that coordinates all components.
"""

import asyncio
import json
import logging
import signal
import sys
import time
from pathlib import Path

# Add core to path
sys.path.insert(0, str(Path(__file__).parent))

from core import SaraConfig, SaraState, event_bus, metrics, security
from core.ai_engine import OllamaEngine, IntentDetector
from core.speech import WakeWordEngine, STTEngine, TTSEngine
from core.memory import ContextMemory
from core.system_control import SystemController
from core.plugin_system import PluginManager

logger = logging.getLogger("sara.main")

class SaraOrchestrator:
    """Main orchestrator for SaraOS."""
    
    def __init__(self):
        self.config = SaraConfig.from_file(Path("/opt/sara/config/sara.json"))
        self.state = SaraState.IDLE
        
        # Components
        self.llm: OllamaEngine = None
        self.intent_detector: IntentDetector = None
        self.wake_word: WakeWordEngine = None
        self.stt: STTEngine = None
        self.tts: TTSEngine = None
        self.memory: ContextMemory = None
        self.system: SystemController = None
        self.plugins: PluginManager = None
        self.ui = None
        
        self._running = False
        self._current_session: str = None
        self._audio_buffer = bytearray()
        self._recording = False
    
    async def initialize(self):
        """Initialize all components."""
        logger.info("=" * 50)
        logger.info("SaraOS Initializing...")
        logger.info("=" * 50)
        
        # Initialize memory first
        self.memory = ContextMemory(self.config)
        self.memory.initialize()
        
        # Initialize LLM
        self.llm = OllamaEngine(self.config)
        await self.llm.initialize()
        
        # Initialize intent detector
        self.intent_detector = IntentDetector(self.llm)
        
        # Initialize speech pipeline
        self.wake_word = WakeWordEngine(self.config)
        self.wake_word.initialize()
        self.wake_word.on_wake_word(self._on_wake_word)
        
        self.stt = STTEngine(self.config)
        
        self.tts = TTSEngine(self.config)
        self.tts.initialize()
        
        # Initialize system controller
        self.system = SystemController(self.config)
        
        # Initialize plugin manager
        self.plugins = PluginManager(self.config.plugins_dir)
        await self.plugins.initialize()
        
        # Setup UI (optional, can run headless)
        try:
            from interface.ui import UIThread
            self.ui = UIThread(self.config)
            self.ui.start()
            await asyncio.sleep(2)  # Let UI initialize
        except Exception as e:
            logger.warning(f"UI not available: {e}")
        
        # Start session
        self._current_session = await self.memory.start_session()
        
        # Setup event subscriptions
        self._setup_events()
        
        logger.info("SaraOS initialization complete")
        
        # Play greeting
        await self.tts.speak_immediate("Hello sir, Sara OS is now online.")
        if self.ui:
            self.ui.show_greeting()
    
    def _setup_events(self):
        """Setup event bus subscriptions."""
        event_bus.subscribe("system_shutdown", self._on_shutdown)
        event_bus.subscribe("system_reboot", self._on_reboot)
    
    async def _on_wake_word(self):
        """Handle wake word detection."""
        logger.info("Wake word detected!")
        await self._set_state(SaraState.LISTENING)
        
        # Play wake sound
        await self._play_wake_sound()
        
        # Start recording
        await self._start_recording()
    
    async def _start_recording(self):
        """Start audio recording for command."""
        self._recording = True
        self._audio_buffer = bytearray()
        
        # Record for up to 5 seconds or until silence
        start_time = time.time()
        silence_start = None
        
        try:
            import sounddevice as sd
            import numpy as np
            
            def callback(indata, frames, time_info, status):
                if not self._recording:
                    raise sd.CallbackStop()
                
                pcm = np.frombuffer(indata, dtype=np.int16)
                energy = np.abs(pcm).mean()
                
                self._audio_buffer.extend(pcm.tobytes())
                
                # Update UI energy
                if self.ui:
                    normalized = min(1.0, energy / 1000)
                    self.ui.set_energy(normalized)
                
                # Detect silence
                if energy < 50:
                    if silence_start is None:
                        silence_start = time.time()
                else:
                    silence_start = None
            
            with sd.RawInputStream(
                samplerate=self.config.sample_rate,
                blocksize=int(self.config.sample_rate * 0.03),
                dtype='int16',
                channels=1,
                callback=callback
            ):
                while self._recording:
                    await asyncio.sleep(0.1)
                    
                    # Stop on timeout
                    if time.time() - start_time > 5:
                        break
                    
                    # Stop on silence (1 second)
                    if silence_start and time.time() - silence_start > 1.0:
                        break
            
            await self._process_audio(bytes(self._audio_buffer))
            
        except ImportError:
            logger.warning("sounddevice not available, using fallback recording")
            await self._fallback_recording()
        except Exception as e:
            logger.error(f"Recording error: {e}")
            await self._set_state(SaraState.ERROR)
        finally:
            self._recording = False
    
    async def _fallback_recording(self):
        """Fallback recording using arecord."""
        proc = await asyncio.create_subprocess_exec(
            "arecord", "-d", "5", "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "raw", "-",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL
        )
        
        data = await proc.stdout.read()
        await proc.wait()
        
        if data:
            await self._process_audio(data)
    
    async def _process_audio(self, audio_data: bytes):
        """Process recorded audio through STT and response pipeline."""
        if not audio_data:
            await self._set_state(SaraState.IDLE)
            return
        
        # STT
        await self._set_state(SaraState.PROCESSING)
        text = await self.stt.transcribe(audio_data)
        
        if not text:
            await self._set_state(SaraState.IDLE)
            return
        
        logger.info(f"User said: {text}")
        await event_bus.emit("user_speech", text)
        
        # Store in memory
        await self.memory.add_message("user", text, self._current_session)
        
        # Generate response
        await self._generate_response(text)
    
    async def _generate_response(self, user_text: str):
        """Generate and execute response to user input."""
        # Detect intent
        intent_data = await self.intent_detector.detect(user_text)
        intent = intent_data.get("intent", "conversation")
        params = intent_data.get("extracted_params", {})
        
        logger.info(f"Detected intent: {intent} (confidence: {intent_data.get('confidence')})")
        
        # System intent handling
        system_intents = [
            "system_shutdown", "system_reboot", "system_sleep",
            "volume_control", "brightness_control", "app_control",
            "file_operation", "network_control", "time_query", "system_status"
        ]
        
        if intent in system_intents:
            await self._set_state(SaraState.EXECUTING)
            success, result = await self.system.execute(intent, params)
            
            if success:
                await self.memory.log_command(intent, params, result, True)
                
                # Generate natural response
                response = await self._generate_natural_response(user_text, result)
            else:
                response = f"I couldn't do that. {result}"
                await self.memory.log_command(intent, params, result, False)
            
            await self._speak_response(response)
        
        # Plugin intent handling
        elif await self._check_plugin_intent(intent):
            await self._set_state(SaraState.EXECUTING)
            success, result = await self.plugins.execute_intent(intent, params)
            
            if success:
                response = await self._generate_natural_response(user_text, result)
            else:
                response = result
            
            await self._speak_response(response)
        
        # Conversation / LLM fallback
        else:
            await self._set_state(SaraState.PROCESSING)
            
            # Build system prompt
            context = await self.memory.get_context_summary(self._current_session)
            system_prompt = f"""You are Sara, an AI assistant for SaraOS. You help the user control their computer through voice commands.
Current context:
{context}

Respond naturally and concisely. If the user wants to perform a system action, guide them on how to ask for it."""
            
            try:
                response = await self.llm.generate(
                    user_text,
                    system_prompt=system_prompt,
                    temperature=0.7
                )
            except Exception as e:
                logger.error(f"LLM generation failed: {e}")
                response = "I'm having trouble thinking right now. Please try again."
            
            await self._speak_response(response)
    
    async def _generate_natural_response(self, user_text: str, result: str) -> str:
        """Generate natural language response for command result."""
        prompt = f"""User asked: '{user_text}'
System result: {result}

Provide a brief, natural response confirming the action. Be concise."""
        
        try:
            response = await self.llm.generate(prompt, temperature=0.5)
            return response.strip()
        except:
            return result
    
    async def _speak_response(self, text: str):
        """Speak response and store in memory."""
        # Store in memory
        await self.memory.add_message("assistant", text, self._current_session)
        
        await self._set_state(SaraState.SPEAKING)
        await self.tts.speak(text)
        
        # Wait for TTS to finish
        while self.tts._speaking:
            await asyncio.sleep(0.1)
        
        await self._set_state(SaraState.IDLE)
    
    async def _check_plugin_intent(self, intent: str) -> bool:
        """Check if any plugin can handle this intent."""
        if not self.plugins:
            return False
        return intent in self.plugins._intent_map
    
    async def _set_state(self, state: SaraState):
        """Update system state."""
        self.state = state
        await event_bus.emit("state_change", state)
        if self.ui:
            self.ui.set_state(state)
        logger.info(f"State: {state.value}")
    
    async def _play_wake_sound(self):
        """Play wake confirmation sound."""
        try:
            # Generate a simple beep or play a sound file
            sound_path = Path("/opt/sara/sounds/wake.wav")
            if sound_path.exists():
                proc = await asyncio.create_subprocess_exec(
                    "aplay", "-q", str(sound_path),
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                await proc.wait()
        except Exception as e:
            logger.debug(f"Could not play wake sound: {e}")
    
    async def _on_shutdown(self, data):
        """Handle shutdown event."""
        await self.shutdown()
    
    async def _on_reboot(self, data):
        """Handle reboot event."""
        await self.shutdown()
    
    async def run(self):
        """Main run loop."""
        self._running = True
        
        # Start wake word listener
        asyncio.create_task(self.wake_word.start_listening())
        
        # Main loop - keep alive
        while self._running:
            await asyncio.sleep(1)
            
            # Health checks
            await self._health_check()
    
    async def _health_check(self):
        """Periodic health check."""
        # Check if LLM is still responsive
        try:
            stats = await self.memory.get_stats()
            logger.debug(f"Memory stats: {stats}")
        except Exception as e:
            logger.warning(f"Health check warning: {e}")
    
    async def shutdown(self):
        """Graceful shutdown."""
        logger.info("Shutting down SaraOS...")
        self._running = False
        
        # End session
        if self.memory:
            await self.memory.end_session(self._current_session)
        
        # Stop components
        if self.wake_word:
            self.wake_word.stop()
        if self.tts:
            self.tts.stop()
        if self.llm:
            await self.llm.shutdown()
        if self.plugins:
            await self.plugins.shutdown()
        if self.memory:
            self.memory.close()
        if self.ui:
            self.ui.stop()
        
        logger.info("SaraOS shutdown complete")

async def main():
    """Entry point."""
    # Setup signal handlers
    sara = SaraOrchestrator()
    
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}")
        asyncio.create_task(sara.shutdown())
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        await sara.initialize()
        await sara.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        await sara.shutdown()
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
