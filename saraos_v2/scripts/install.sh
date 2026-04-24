#!/bin/bash
# SaraOS Installation Script
# Installs SaraOS on an existing Debian/Ubuntu system

set -e

SARA_DIR="/opt/sara"
CONFIG_DIR="$SARA_DIR/config"
USER="sara"

RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() {
    echo -e "${BLUE}[SaraOS]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
    exit 1
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

# Check if root
if [ "$EUID" -ne 0 ]; then
    error "Please run as root (sudo bash install.sh)"
fi

log "========================================"
log "  SaraOS Installer v1.0"
log "========================================"

# Detect OS
if [ -f /etc/os-release ]; then
    . /etc/os-release
    OS=$NAME
    VER=$VERSION_ID
    log "Detected: $OS $VER"
else
    error "Cannot detect operating system"
fi

# Update system
log "Updating package lists..."
apt update

# Install dependencies
log "Installing dependencies..."

PACKAGES=(
    # Python
    python3
    python3-pip
    python3-venv
    
    # Build tools
    git
    build-essential
    cmake
    pkg-config
    
    # Audio
    libportaudio2
    libasound2-dev
    portaudio19-dev
    python3-pyaudio
    alsa-utils
    pulseaudio
    
    # Math/ML libraries
    libopenblas-dev
    libomp-dev
    
    # Display
    dbus-x11
    xserver-xorg
    x11-xserver-utils
    
    # Window manager
    openbox
    lightdm
    
    # System utilities
    network-manager
    htop
    nano
    
    # Boot
    plymouth
    plymouth-themes
    grub2-common
)

apt install -y "${PACKAGES[@]}" || warn "Some packages may have failed"

# Create sara user if not exists
if ! id "$USER" &>/dev/null; then
    log "Creating SaraOS user..."
    useradd -m -s /bin/bash -G sudo,audio,video,input "$USER"
    echo "$USER:saraos" | chpasswd
    success "User 'sara' created (password: saraos)"
else
    log "User 'sara' already exists"
fi

# Create directory structure
log "Creating SaraOS directories..."
mkdir -p "$SARA_DIR"/{core,models,interface,plugins,config,logs,data,sounds}
mkdir -p "$CONFIG_DIR"
chown -R "$USER:$USER" "$SARA_DIR"

# Install Python dependencies
log "Installing Python packages..."
pip3 install --upgrade pip

# Install packages with retry logic
pip3 install PyQt6 psutil numpy aiohttp requests || warn "Some pip packages failed"

# Try to install AI packages
pip3 install ollama pyttsx3 2>/dev/null || warn "Some AI packages failed, will retry"

# Install audio packages
pip3 install pvporcupine sounddevice 2>/dev/null || warn "Audio packages may need manual install"

# Copy source files
log "Installing SaraOS files..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$(dirname "$SCRIPT_DIR")"

cp -r "$SOURCE_DIR/core" "$SARA_DIR/"
cp -r "$SOURCE_DIR/interface" "$SARA_DIR/"
cp -r "$SOURCE_DIR/plugins" "$SARA_DIR/"
cp -r "$SOURCE_DIR/system" "$SARA_DIR/"
cp -r "$SOURCE_DIR/scripts" "$SARA_DIR/"
cp "$SOURCE_DIR/main.py" "$SARA_DIR/"
cp "$SOURCE_DIR/requirements.txt" "$SARA_DIR/"
cp "$SOURCE_DIR/README.md" "$SARA_DIR/"

chown -R "$USER:$USER" "$SARA_DIR"

# Create default config
cat > "$CONFIG_DIR/sara.json" << 'EOF'
{
    "base_dir": "/opt/sara",
    "models_dir": "/opt/sara/models",
    "config_dir": "/opt/sara/config",
    "plugins_dir": "/opt/sara/plugins",
    "logs_dir": "/opt/sara/logs",
    "primary_llm": "llama3",
    "secondary_llm": "mistral",
    "stt_model": "base",
    "tts_voice": "en_US-amy-medium",
    "wake_word_model": "hey-sara",
    "sample_rate": 16000,
    "channels": 1,
    "chunk_duration_ms": 30,
    "fullscreen": true,
    "theme": "dark",
    "accent_color": "#00d4ff",
    "auto_start": true,
    "log_level": "INFO",
    "max_context_length": 4096
}
EOF

chown "$USER:$USER" "$CONFIG_DIR/sara.json"

# Setup systemd service
log "Configuring systemd service..."
cp "$SARA_DIR/system/systemd/sara.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable sara.service

# Configure auto-login
log "Configuring auto-login..."
mkdir -p /etc/lightdm/lightdm.conf.d
cat > /etc/lightdm/lightdm.conf.d/50-saraos.conf << 'EOF'
[Seat:*]
autologin-user=sara
autologin-user-timeout=0
user-session=openbox
EOF

# Create Openbox autostart
log "Configuring Openbox..."
mkdir -p /etc/xdg/openbox
cat > /etc/xdg/openbox/autostart << 'EOF'
# SaraOS Openbox Configuration
# Disable screen blanking
xset s off
xset -dpms
xset s noblank

# Set cursor
xsetroot -cursor_name left_ptr &

# Hide mouse cursor when idle
unclutter -idle 1 &
EOF

# Install GRUB theme
log "Installing boot theme..."
bash "$SARA_DIR/system/grub/install-theme.sh" 2>/dev/null || warn "GRUB theme install skipped"

# Install Plymouth theme
log "Installing Plymouth theme..."
mkdir -p /usr/share/plymouth/themes/saraos
cp "$SARA_DIR/system/plymouth/"* /usr/share/plymouth/themes/saraos/ 2>/dev/null || warn "Plymouth theme files not found"

# Setup models (optional)
read -p "Download AI models now? This may take 10-30 minutes (y/N): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    log "Downloading AI models..."
    bash "$SARA_DIR/scripts/setup-models.sh" || warn "Model download had issues"
else
    log "Skipping model download. Run '$SARA_DIR/scripts/setup-models.sh' later."
fi

# Set permissions
chown -R "$USER:$USER" "$SARA_DIR"
chmod +x "$SARA_DIR/main.py"
chmod +x "$SARA_DIR/scripts/"*.sh
chmod +x "$SARA_DIR/system/grub/install-theme.sh"

success "========================================"
success "  SaraOS Installation Complete!"
success "========================================"
echo ""
log "System user: sara (password: saraos)"
log "Install dir: $SARA_DIR"
echo ""
log "Next steps:"
echo "  1. Reboot: sudo reboot"
echo "  2. SaraOS will start automatically"
echo "  3. Say 'Hey Computer' to activate"
echo ""
log "Manual start: sudo systemctl start sara"
log "View logs:    sudo journalctl -u sara -f"
echo ""
log "Documentation: $SARA_DIR/docs/"
echo ""
