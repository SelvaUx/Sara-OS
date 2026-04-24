<div align="center">
  <h1>🤖 Sara OS</h1>
  <p><b>An AI-Powered Voice Operating System Built by Selva Pandi</b></p>
  <p>Inspired by Jarvis, Built for the Future.</p>
</div>

---

## 📖 Overview

Sara OS is a voice-first intelligent operating system that listens, thinks, and responds. It integrates advanced Artificial Intelligence (LLMs, Wake Words, STT, and TTS) to give you absolute control over your computer using natural language. 

This repository contains two distinct versions of the system, each tailored for different use cases and complexity levels:

### ⚡ [Sara OS V1 (Lite)](saraos_v1)
A lightweight, fast, and modular voice assistant layered on top of Linux.
- **Architecture**: Simple script-based modules (`sara_core` and `system_control`).
- **Use Case**: Best for older hardware, quick prototyping, or users who want a simple rule-based voice interface without heavy AI models.
- **Key Features**: Wake Word via Porcupine, Speech-to-Text via Whisper, Text-to-Speech via Pyttsx3/Coqui.

### 🚀 [Sara OS V2 (Advanced)](saraos_v2)
A fully-fledged, bootable Linux-based operating system with a cinematic Jarvis-style interface.
- **Architecture**: Asyncio-based orchestrator, PyQt6 UI thread, EventBus system.
- **Use Case**: Best for high-end systems, home automation hubs, or users wanting a futuristic desktop UI.
- **Key Features**: Offline local LLM inference (Ollama/Llama 3), intent detection, Piper TTS, and custom boot animations.

---

## 📁 Repository Structure

```
Sara-OS/
├── saraos_v1/             # The lightweight, script-driven version
│   ├── config/            # YAML configurations
│   ├── plugins/           # Custom capability plugins
│   └── main.py            # Simple synchronous entry point
│
└── saraos_v2/             # The advanced, UI-driven version
    ├── config/            # JSON configurations
    ├── core/              # Async EventBus & AI Engine
    ├── interface/         # PyQt6 cinematic Jarvis UI
    └── main.py            # Async orchestrator entry point
```

---

## 🛠️ Getting Started

To get started, navigate to the version you wish to use and follow its dedicated `README.md` instructions.

- **For a quick Python script-based assistant**, check out [Sara OS V1](saraos_v1/README.md).
- **For a full Jarvis-style OS and Bootable ISO**, check out [Sara OS V2](saraos_v2/README.md).

---

## 🔐 Security & Privacy
Both versions of Sara OS are designed with privacy in mind. Voice processing, natural language understanding, and command execution can all be run **100% offline and locally**, ensuring your data never leaves your machine unless you explicitly use a cloud-based plugin.

---

<div align="center">
  <p><i>"Hello sir, Sara OS is now online."</i></p>
</div>
