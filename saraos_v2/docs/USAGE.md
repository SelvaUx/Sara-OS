# SaraOS User Guide

## Getting Started

### First Boot

When SaraOS boots for the first time:

1. **Boot Screen**: Custom Plymouth animation with rotating AI core
2. **Voice Greeting**: "Hello sir, Sara OS is now online."
3. **UI Appears**: Fullscreen Jarvis-style interface with:
   - Central animated AI core
   - System stats panel (CPU, RAM, Time)
   - Voice interaction overlay at bottom

### Basic Interaction

SaraOS is primarily voice-controlled. Say:

> **"Hey Sara"** or **"Hey Computer"**

Wait for the core to turn green (listening mode), then speak your command.

---

## Voice Commands

### System Control

| Command | Action |
|---------|--------|
| "Hey Sara, shutdown the computer" | Power off |
| "Hey Sara, restart" | Reboot |
| "Hey Sara, go to sleep" | Suspend |
| "Hey Sara, what's the system status?" | CPU/RAM/Disk usage |

### Volume & Audio

| Command | Action |
|---------|--------|
| "Set volume to 50%" | Set specific level |
| "Turn up the volume" | Increase by 10% |
| "Turn down the volume" | Decrease by 10% |
| "Mute" | Mute audio |
| "Unmute" | Unmute audio |

### Display

| Command | Action |
|---------|--------|
| "Set brightness to 70%" | Set specific level |
| "Increase brightness" | Increase by 10% |
| "Dim the screen" | Decrease by 10% |

### Applications

| Command | Action |
|---------|--------|
| "Open browser" | Launch Firefox |
| "Open terminal" | Launch terminal |
| "Open files" | Launch file manager |
| "Close browser" | Kill Firefox |
| "Open calculator" | Launch calculator |

### Network

| Command | Action |
|---------|--------|
| "Turn on WiFi" | Enable WiFi |
| "Turn off WiFi" | Disable WiFi |
| "Turn on Bluetooth" | Enable Bluetooth |
| "What's my network status?" | Show connections |

### Files

| Command | Action |
|---------|--------|
| "List files in home" | List home directory |
| "Create file notes.txt" | Create empty file |
| "Search for documents" | Find files |

### Time & Info

| Command | Action |
|---------|--------|
| "What time is it?" | Current time |
| "What's today's date?" | Current date |

---

## Conversation Mode

For general questions and conversation, simply ask:

- "Hey Sara, how are you?"
- "Hey Sara, what can you do?"
- "Hey Sara, explain quantum computing"
- "Hey Sara, tell me a joke"

Sara uses local LLM inference for natural conversations.

---

## Plugin Commands

### Calculator

- "Calculate 15 times 23"
- "What's 100 divided by 7?"
- "Convert 5 feet to meters"
- "Convert 30 Celsius to Fahrenheit"

### Weather (requires internet)

- "What's the weather?"
- "Weather forecast for 3 days"

### Smart Home (requires MQTT setup)

- "Turn on the living room light"
- "Set thermostat to 22 degrees"
- "Lock the front door"
- "Activate movie scene"

---

## UI Elements

### Central Core Animation

| Color | State |
|-------|-------|
| Blue (pulsing slowly) | Idle |
| Green (pulsing with voice) | Listening |
| Yellow (spinning fast) | Processing |
| Cyan (pulsing with speech) | Speaking |
| Orange | Executing command |
| Red | Error |

### HUD Panels

- **CPU**: Real-time CPU usage percentage
- **RAM**: Memory usage percentage
- **Time**: Current time (24-hour format)

### Voice Overlay

- **Top (green text)**: Shows what you said
- **Bottom (blue text)**: Shows Sara's response

---

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `Escape` | Exit fullscreen / Show menu |
| `Ctrl+Alt+T` | Open terminal |
| `Ctrl+Alt+Del` | System menu |

---

## Advanced Usage

### Plugin Development

Create custom plugins in `/opt/sara/plugins/`:

```python
from core.plugin_system import SaraPlugin, PluginInfo

class MyPlugin(SaraPlugin):
    info = PluginInfo(
        name="My Plugin",
        version="1.0.0",
        description="My custom plugin",
        author="Your Name",
        intents=["my_intent"],
        priority=5
    )
    
    async def execute(self, intent, params):
        if intent == "my_intent":
            return True, "Success!"
        return False, "Unknown intent"
```

Plugins are automatically detected and loaded.

### Configuration

Edit `/opt/sara/config/sara.json`:

```json
{
    "primary_llm": "llama3",
    "secondary_llm": "mistral",
    "wake_word_model": "hey-sara",
    "tts_voice": "en_US-amy-medium",
    "fullscreen": true,
    "theme": "dark",
    "accent_color": "#00d4ff",
    "max_context_length": 4096
}
```

### Logs

View system logs:

```bash
# Main log
tail -f /opt/sara/logs/sara.log

# Service log
journalctl -u sara -f

# Error log
tail -f /opt/sara/logs/sara_error.log
```

### Model Management

```bash
# List installed models
ollama list

# Pull new model
ollama pull codellama

# Switch models in config
# Edit /opt/sara/config/sara.json
```

---

## Tips for Best Experience

1. **Speak clearly** - Enunciate words for better STT accuracy
2. **Wait for wake confirmation** - Watch the core turn green
3. **One command at a time** - Give one instruction per wake word
4. **Quiet environment** - Reduce background noise
5. **Use natural language** - No need for specific syntax

---

## Offline Capabilities

SaraOS works entirely offline with:
- Local LLM inference (Llama 3, Mistral)
- On-device speech recognition (Whisper)
- Local text-to-speech (Piper)
- Wake word detection (Porcupine)

Internet is only needed for:
- Weather information
- Software updates
- Web search (optional)

---

## Getting Help

- **Voice**: "Hey Sara, what can you do?"
- **Terminal**: `saraos-help`
- **Documentation**: `/opt/sara/docs/`
