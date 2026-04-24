# SaraOS Installation Guide

## Overview

SaraOS is an AI-powered operating system featuring a voice-first interface, offline AI capabilities, and a cinematic Jarvis-style UI. This guide covers installation from source and ISO deployment.

---

## System Requirements

### Minimum Requirements
- **CPU**: x86_64, 4 cores (8+ recommended for LLM inference)
- **RAM**: 8 GB (16 GB recommended)
- **Storage**: 20 GB free space
- **Audio**: Microphone and speakers
- **Display**: 1024x768 (1920x1080 recommended)

### Recommended Hardware
- **CPU**: Intel i5/i7 or AMD Ryzen 5/7 (newer generations with AVX2)
- **RAM**: 16 GB DDR4+
- **GPU**: Optional - helps with UI rendering
- **Storage**: SSD strongly recommended
- **Audio**: USB microphone for better voice recognition

---

## Method 1: ISO Installation (Recommended)

### Step 1: Download or Build ISO

**Option A: Download Pre-built ISO**
```bash
# Download from releases page
wget https://github.com/saraos/releases/saraos-1.0-amd64.iso
```

**Option B: Build from Source**
```bash
# Clone repository
git clone https://github.com/saraos/saraos.git
cd saraos

# Install build dependencies
sudo apt install cubic xorriso isolinux squashfs-tools

# Run build script
sudo bash iso-build/build-iso.sh
```

### Step 2: Create Bootable USB

```bash
# Identify USB device
lsblk

# Write ISO to USB (replace sdX with your device)
sudo dd if=saraos-1.0-amd64.iso of=/dev/sdX bs=4M status=progress
sync
```

### Step 3: Install to Disk

1. Boot from USB drive
2. SaraOS will load the live environment
3. The installer will start automatically, or:
4. Run `saraos-install` from terminal
5. Follow on-screen prompts

### Step 4: First Boot

After installation, SaraOS will:
1. Boot with custom Plymouth theme
2. Show Jarvis-style UI
3. Play voice greeting: "Hello sir, Sara OS is now online."

---

## Method 2: Manual Installation on Existing Linux

### Step 1: Install Dependencies

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install base packages
sudo apt install -y \
    python3 python3-pip python3-venv \
    git build-essential cmake pkg-config \
    libopenblas-dev libportaudio2 \
    libasound2-dev portaudio19-dev \
    python3-pyaudio alsa-utils pulseaudio \
    dbus-x11 xserver-xorg \
    openbox lightdm \
    network-manager \
    plymouth plymouth-themes

# Install Python packages
pip3 install --user \
    PyQt6 psutil numpy aiohttp requests \
    pvporcupine sounddevice faster-whisper \
    piper-tts pyttsx3 ollama
```

### Step 2: Create SaraOS User

```bash
sudo useradd -m -s /bin/bash -G sudo,audio,video sara
sudo mkdir -p /opt/sara
sudo chown sara:sara /opt/sara
```

### Step 3: Install SaraOS

```bash
# Clone SaraOS
cd /opt/sara
sudo git clone https://github.com/saraos/saraos.git .
sudo chown -R sara:sara /opt/sara

# Install models
sudo bash scripts/setup-models.sh

# Configure systemd
sudo cp system/systemd/sara.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable sara
```

### Step 4: Configure Boot

```bash
# Install GRUB theme
sudo bash system/grub/install-theme.sh

# Install Plymouth theme
sudo mkdir -p /usr/share/plymouth/themes/saraos
sudo cp system/plymouth/* /usr/share/plymouth/themes/saraos/
sudo update-alternatives --install \
    /usr/share/plymouth/themes/default.plymouth default.plymouth \
    /usr/share/plymouth/themes/saraos/saraos.plymouth 100
sudo update-initramfs -u

# Configure auto-login
sudo mkdir -p /etc/lightdm/lightdm.conf.d
cat | sudo tee /etc/lightdm/lightdm.conf.d/50-saraos.conf <<EOF
[Seat:*]
autologin-user=sara
autologin-user-timeout=0
user-session=openbox
EOF
```

### Step 5: Start SaraOS

```bash
# Start service
sudo systemctl start sara

# Or run manually for debugging
python3 /opt/sara/main.py
```

---

## Method 3: Docker Deployment (Development)

```bash
# Build Docker image
docker build -t saraos .

# Run container
docker run -it \
    --device /dev/snd \
    -e DISPLAY=$DISPLAY \
    -v /tmp/.X11-unix:/tmp/.X11-unix \
    saraos
```

---

## Post-Installation

### Voice Training

SaraOS works with any voice out of the box. For better recognition:

1. Speak clearly and at normal volume
2. Use the wake phrase "Hey Sara" or "Hey Computer"
3. Wait for the listening indicator before speaking commands

### Customization

Edit `/opt/sara/config/sara.json`:

```json
{
    "primary_llm": "llama3",
    "secondary_llm": "mistral",
    "wake_word_model": "hey-sara",
    "tts_voice": "en_US-amy-medium",
    "fullscreen": true,
    "theme": "dark",
    "accent_color": "#00d4ff"
}
```

### Adding Plugins

Place Python files in `/opt/sara/plugins/`:

```bash
sudo cp my_plugin.py /opt/sara/plugins/
# Plugin will be auto-loaded
```

---

## Troubleshooting

### No Audio

```bash
# Check audio devices
aplay -l
arecord -l

# Test microphone
arecord -d 5 test.wav && aplay test.wav

# Check PulseAudio
pulseaudio --check || pulseaudio --start
```

### LLM Not Responding

```bash
# Check Ollama
systemctl status ollama
ollama list

# Pull models manually
ollama pull llama3
ollama pull mistral
```

### UI Not Starting

```bash
# Check logs
tail -f /opt/sara/logs/sara.log

# Check display
echo $DISPLAY
xauth list

# Test UI manually
cd /opt/sara && python3 -c "from interface.ui import SaraUI; print('OK')"
```

### Wake Word Not Detecting

```bash
# Test microphone input
arecord -d 3 -f S16_LE -r 16000 test.raw

# Check Porcupine
python3 -c "import pvporcupine; print('OK')"
```

---

## Uninstall

```bash
# Stop service
sudo systemctl stop sara
sudo systemctl disable sara

# Remove files
sudo rm -rf /opt/sara
sudo rm /etc/systemd/system/sara.service

# Restore GRUB
sudo cp /etc/default/grub.bak /etc/default/grub 2>/dev/null || true
sudo update-grub

# Restore Plymouth
sudo update-alternatives --auto default.plymouth
sudo update-initramfs -u
```

---

## Getting Help

- **Documentation**: https://saraos.local/docs
- **Issues**: https://github.com/saraos/issues
- **Community**: https://saraos.community
