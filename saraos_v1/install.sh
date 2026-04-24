#!/usr/bin/env bash
# ╔══════════════════════════════════════════════════════════╗
# ║          Sara OS — Automated Setup Script               ║
# ║          Run as: sudo bash install.sh                   ║
# ╚══════════════════════════════════════════════════════════╝

set -euo pipefail
COLOR_GREEN="\033[0;32m"
COLOR_CYAN="\033[0;36m"
COLOR_YELLOW="\033[1;33m"
COLOR_RESET="\033[0m"

banner() { echo -e "\n${COLOR_CYAN}═══ $1 ═══${COLOR_RESET}"; }
ok()     { echo -e "${COLOR_GREEN}  ✅ $1${COLOR_RESET}"; }
warn()   { echo -e "${COLOR_YELLOW}  ⚠️  $1${COLOR_RESET}"; }

SARA_DIR="/opt/sara_os"
SARA_USER="saraos"
SARA_LOG="/var/log/sara_os.log"
SARA_LIB="/var/lib/sara"

# ── 1. System Dependencies ─────────────────────────────────

banner "Installing system dependencies"
apt-get update -qq
apt-get install -y \
    python3 python3-pip python3-venv \
    portaudio19-dev \
    libespeak-dev espeak-ng \
    aplay alsa-utils \
    brightnessctl \
    ffmpeg \
    libsndfile1 \
    build-essential \
    network-manager \
    notify-send \
    git curl wget
ok "System packages installed"

# ── 2. Install Ollama (Local LLM) ──────────────────────────

banner "Installing Ollama (local LLM runtime)"
if ! command -v ollama &> /dev/null; then
    curl -fsSL https://ollama.ai/install.sh | sh
    ok "Ollama installed"
else
    warn "Ollama already installed — skipping"
fi

# Start Ollama and pull Mistral
systemctl enable ollama --now || true
sleep 3
ollama pull mistral || warn "Could not pull mistral — pull manually: ollama pull mistral"
ok "Ollama ready with Mistral"

# ── 3. Create Sara User ────────────────────────────────────

banner "Creating system user"
if ! id "$SARA_USER" &>/dev/null; then
    useradd -r -s /bin/false -d "$SARA_DIR" "$SARA_USER"
    usermod -aG audio,video,plugdev "$SARA_USER"
    ok "User '$SARA_USER' created"
else
    warn "User '$SARA_USER' already exists"
fi

# ── 4. Copy Files ──────────────────────────────────────────

banner "Deploying Sara OS to $SARA_DIR"
mkdir -p "$SARA_DIR"
cp -r . "$SARA_DIR/"
mkdir -p "$SARA_LIB" "$SARA_LOG" /var/log
touch "$SARA_LOG"
chown -R "$SARA_USER:$SARA_USER" "$SARA_DIR" "$SARA_LIB"
chmod 755 "$SARA_DIR"
ok "Files deployed"

# ── 5. Python Virtual Environment ─────────────────────────

banner "Setting up Python virtual environment"
python3 -m venv "$SARA_DIR/venv"
"$SARA_DIR/venv/bin/pip" install --upgrade pip -q
"$SARA_DIR/venv/bin/pip" install -r "$SARA_DIR/requirements.txt" -q
ok "Python dependencies installed"

# ── 6. Config ──────────────────────────────────────────────

banner "Finalising configuration"
if [ ! -f "$SARA_DIR/config/.env" ]; then
    echo "# Sara OS environment variables" > "$SARA_DIR/config/.env"
    echo "SARA_ENV=production"              >> "$SARA_DIR/config/.env"
fi
chown -R "$SARA_USER:$SARA_USER" "$SARA_DIR/config"
ok "Config ready"

# ── 7. Systemd Service ─────────────────────────────────────

banner "Installing systemd service"
cp "$SARA_DIR/services/sara.service" /etc/systemd/system/sara_os.service
systemctl daemon-reload
systemctl enable sara_os
ok "Service installed and enabled"

# ── 8. Done! ───────────────────────────────────────────────

echo ""
echo -e "${COLOR_GREEN}╔══════════════════════════════════════════════╗${COLOR_RESET}"
echo -e "${COLOR_GREEN}║   🎉  Sara OS Installation Complete!          ║${COLOR_RESET}"
echo -e "${COLOR_GREEN}╚══════════════════════════════════════════════╝${COLOR_RESET}"
echo ""
echo "  Start Sara OS now:   systemctl start sara_os"
echo "  Check status:        systemctl status sara_os"
echo "  View logs:           journalctl -u sara_os -f"
echo "  Edit config:         nano $SARA_DIR/config/settings.yaml"
echo ""
echo -e "${COLOR_YELLOW}  ⚠️  Add your Porcupine access key in settings.yaml${COLOR_RESET}"
echo ""
