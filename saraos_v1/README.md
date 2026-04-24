<div align="center">
  <h1>🤖 Sara OS V1 (Lite)</h1>
  <p><b>A Lightweight AI-Powered Voice Operating System</b></p>
  <p><i>"Built by Selva Pandi, inspired by Jarvis, built for the future."</i></p>
</div>

---

Sara OS V1 is a voice-first intelligent operating system layered on top of Linux. Say **"Hey Sara"** — and your OS listens. This version is built for rapid prototyping, lightweight execution, and modularity via simple Python scripts.

## 🏗️ Architecture Overview

```mermaid
graph TD
    User((User)) -->|Voice| VoiceInterface
    VoiceInterface --> WakeWord[Wake Word: Porcupine]
    WakeWord --> STT[STT: Whisper]
    STT --> NLP[NLP: Intent Engine]
    NLP --> TaskExecutor[Task Executor]
    TaskExecutor --> SystemControl[System Control Layer]
    SystemControl --> LinuxBase[Linux OS Base]
    TaskExecutor --> Plugins[Plugin System]
    TaskExecutor --> TTS[TTS: Coqui / pyttsx3]
    TTS --> User
```

## ⚡ Quick Start

### Prerequisites
- Ubuntu 22.04 / Debian 12 (or any modern Linux)
- Python 3.10+
- Microphone + Speakers
- ~4GB RAM (8GB recommended with Whisper medium)

### 1. Install

```bash
sudo bash install.sh
```

### 2. Configure

Edit `config/settings.yaml`:
| Setting | Description |
|---------|-------------|
| `user.name` | Your name (Sara greets you personally) |
| `wake_word.porcupine_access_key` | Free key from picovoice.ai |
| `nlp.engine` | `local_llm` (needs Ollama) or `rule_based` |
| `stt.whisper_model` | `tiny` (fast) → `medium` (accurate) |
| `tts.engine` | `pyttsx3` (fast) or `coqui` (natural) |

### 3. Run

```bash
# Development mode
python main.py

# Production (systemd)
sudo systemctl start sara_os
```

## 🎙️ Voice Commands

| Say This | Sara Does |
|----------|-----------|
| `Hey Sara, open Firefox` | Launches Firefox browser |
| `Hey Sara, what time is it?` | Tells current time |
| `Hey Sara, shutdown the system` | Powers off PC |
| `Hey Sara, what's the weather?` | Opens weather forecast plugin |

## 🧩 Writing Your Own Plugin

Create a file in `plugins/`:

```python
from sara_core.plugins.plugin_manager import SaraPlugin
from sara_core.nlp.intent_engine import Intent

class MyPlugin(SaraPlugin):
    name = "my_plugin"
    description = "Does something awesome"
    supported_intents = ["my_custom_intent"]
    version = "1.0.0"

    async def execute(self, intent: Intent, memory) -> str:
        return "I handled it!"
```

## 🔧 Performance Tuning

- **Fastest**: `whisper_model: tiny`, `nlp.engine: rule_based`, `tts.engine: pyttsx3` (~512MB RAM)
- **Best Quality**: `whisper_model: medium`, `nlp.engine: local_llm`, `tts.engine: coqui` (~6GB RAM)

---
*Sara OS V1 — Born from imagination, built for tomorrow.*
