<div align="center">
  <h1>🌌 Sara OS V2 (Advanced)</h1>
  <p><b>A Fully Bootable Jarvis-Style Operating System</b></p>
  <p><i>"Hello sir, Sara OS is now online."</i></p>
</div>

---

SaraOS V2 is a fully bootable Linux-based operating system that integrates an advanced, event-driven voice AI assistant with a cinematic Jarvis-style graphical interface, operating entirely offline.

## 🌟 Features

- **Voice-First Interface**: Natural language control of your entire system.
- **Offline AI Stack**: Local LLM inference (Ollama), speech recognition (Whisper), and synthesis (Piper).
- **Jarvis-Style UI**: Cinematic animated interface built with PyQt6, featuring real-time system monitoring.
- **Modular Plugin System**: Extensible async architecture for custom capabilities.
- **Full System Control**: Apps, files, network, power, volume, brightness.

## 🏗️ Architecture

```mermaid
flowchart LR
    Audio[Audio Capture] --> Wake[Wake Word: Porcupine]
    Wake --> STT[STT: Whisper]
    STT --> Intent[Intent: Ollama / Rules]
    Intent --> EventBus{Event Bus}
    EventBus --> System[System Actions]
    EventBus --> Plugin[Plugin Manager]
    System --> TTS[TTS: Piper]
    Plugin --> TTS
    EventBus -.-> UI[PyQt6 Interface]
```

## ⚡ Quick Start

### Run from Source

```bash
# Install dependencies
pip install -r requirements.txt

# Download AI models
bash scripts/setup-models.sh

# Run
python3 main.py
```

### Configuration
Edit `config/sara.json`:
```json
{
    "primary_llm": "llama3",
    "tts_voice": "en_US-amy-medium",
    "fullscreen": true,
    "accent_color": "#00d4ff"
}
```

## 🎙️ Voice Commands

Say **"Hey Sara"** or **"Hey Computer"** to activate, then:

| Category | Commands |
|----------|----------|
| **System** | "Shutdown the computer", "System status" |
| **Media** | "Set volume to 50%", "Mute" |
| **Apps** | "Open browser", "Open terminal" |
| **Files** | "List files", "Create document.txt" |
| **Chat** | "Explain quantum physics", "How are you?" |

## 🧩 Plugin Development

Place your plugin in `/opt/sara/plugins/`. It will be auto-loaded via hot-reload:

```python
from core.plugin_system import SaraPlugin, PluginInfo

class MyPlugin(SaraPlugin):
    info = PluginInfo(
        name="My Plugin",
        version="1.0.0",
        intents=["my_command"],
        priority=5
    )
    
    async def execute(self, intent, params):
        return True, "Command executed!"
```

## 💻 Hardware Requirements

- **Minimum**: x86_64 CPU, 4 cores, 8 GB RAM, 20 GB Storage.
- **Recommended**: 8+ cores, 16 GB RAM, SSD, high-quality microphone.

---
**Sara OS V2** - The future of human-computer interaction, today.
