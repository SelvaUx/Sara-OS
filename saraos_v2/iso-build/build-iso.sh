#!/bin/bash
# SaraOS ISO Build Script
# Uses Cubic to create custom Ubuntu/Debian ISO

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SARAOS_DIR="/opt/sara"
OUTPUT_DIR="$SCRIPT_DIR/../output"
ISO_NAME="saraos-1.0-amd64.iso"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

log() {
    echo -e "${BLUE}[SaraOS Build]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
    exit 1
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    error "Please run as root"
fi

# Check base ISO
BASE_ISO="$SCRIPT_DIR/ubuntu-22.04.4-minimal-amd64.iso"
if [ ! -f "$BASE_ISO" ]; then
    log "Downloading base Ubuntu minimal ISO..."
    wget -O "$BASE_ISO" \
        "https://cdimage.ubuntu.com/ubuntu-server/jammy/daily-live/current/jammy-server-amd64.iso" \
        || error "Failed to download base ISO"
fi

# Check if Cubic is installed
if ! command -v cubic &> /dev/null; then
    log "Installing Cubic..."
    apt-add-repository ppa:cubic-wizard/release -y
    apt update
    apt install cubic -y
fi

# Create custom project directory
PROJECT_DIR="$SCRIPT_DIR/cubic-project"
mkdir -p "$PROJECT_DIR"

log "Starting Cubic ISO build..."
log "Base ISO: $BASE_ISO"
log "Output: $OUTPUT_DIR/$ISO_NAME"

# Alternative: Manual chroot build if Cubic not available
build_manual() {
    log "Using manual chroot build method..."
    
    CHROOT_DIR="$PROJECT_DIR/chroot"
    mkdir -p "$CHROOT_DIR"
    
    # Mount ISO and extract
    MOUNT_DIR="$PROJECT_DIR/mount"
    mkdir -p "$MOUNT_DIR"
    
    mount -o loop "$BASE_ISO" "$MOUNT_DIR"
    
    # Extract squashfs
    SQUASHFS="$MOUNT_DIR/casper/filesystem.squashfs"
    if [ -f "$SQUASHFS" ]; then
        unsquashfs -f -d "$CHROOT_DIR" "$SQUASHFS"
    else
        error "Could not find filesystem.squashfs"
    fi
    
    # Prepare chroot
    mount --bind /dev "$CHROOT_DIR/dev"
    mount --bind /proc "$CHROOT_DIR/proc"
    mount --bind /sys "$CHROOT_DIR/sys"
    mount --bind /run "$CHROOT_DIR/run"
    
    # Copy DNS config
    cp /etc/resolv.conf "$CHROOT_DIR/etc/"
    
    # Enter chroot and customize
    chroot "$CHROOT_DIR" /bin/bash << 'CHROOT_EOF'
#!/bin/bash
set -e

# Update packages
apt update
apt upgrade -y

# Remove unnecessary packages
apt remove -y \
    thunderbird \
    libreoffice* \
    gnome-games* \
    aisleriot \
    gnome-mahjongg \
    gnome-mines \
    gnome-sudoku \
    transmission-gtk \
    cheese \
    shotwell \
    rhythmbox \
    totem \
    2>/dev/null || true

apt autoremove -y

# Install core dependencies
apt install -y \
    python3 \
    python3-pip \
    python3-venv \
    git \
    build-essential \
    cmake \
    pkg-config \
    libopenblas-dev \
    libportaudio2 \
    libasound2-dev \
    portaudio19-dev \
    python3-pyaudio \
    alsa-utils \
    pulseaudio \
    dbus-x11 \
    xserver-xorg \
    x11-xserver-utils \
    openbox \
    lxterminal \
    feh \
    pcmanfm \
    lightdm \
    network-manager \
    plymouth \
    plymouth-themes \
    grub2-common \
    grub-pc-bin \
    isolinux \
    syslinux \
    syslinux-common \
    squashfs-tools \
    xorriso \
    mtools

# Install Python packages
pip3 install --no-cache-dir \
    PyQt6 \
    psutil \
    numpy \
    aiohttp \
    requests \
    pvporcupine \
    sounddevice \
    faster-whisper \
    piper-tts \
    pyttsx3 \
    ollama

# Create SaraOS user
useradd -m -s /bin/bash -G sudo,audio,video sara || true

# Set up SaraOS directory structure
mkdir -p /opt/sara/{core,models,interface,plugins,config,logs,data,sounds}

# Create systemd service
mkdir -p /etc/systemd/system
cat > /etc/systemd/system/sara.service << 'EOF'
[Unit]
Description=SaraOS AI Assistant
After=graphical.target sound.target

[Service]
Type=simple
User=sara
Group=sara
WorkingDirectory=/opt/sara
Environment="HOME=/home/sara"
Environment="DISPLAY=:0"
ExecStart=/usr/bin/python3 /opt/sara/main.py
Restart=always
RestartSec=3

[Install]
WantedBy=graphical.target
EOF

# Enable service
systemctl enable sara.service

# Configure auto-login
mkdir -p /etc/lightdm/lightdm.conf.d
cat > /etc/lightdm/lightdm.conf.d/50-saraos.conf << 'EOF'
[Seat:*]
autologin-user=sara
autologin-user-timeout=0
user-session=openbox
EOF

# Create Openbox autostart
cat > /etc/xdg/openbox/autostart << 'EOF'
# SaraOS Openbox autostart
# Disable screen blanking
xset -dpms
xset s off

# Set background
feh --bg-scale /opt/sara/system/grub/background.png &

# Start SaraOS (systemd will handle this, but ensure display)
EOF

# Set hostname
hostnamectl set-hostname saraos

# Configure Plymouth
update-alternatives --install /usr/share/plymouth/themes/default.plymouth default.plymouth \
    /usr/share/plymouth/themes/saraos/saraos.plymouth 100 || true

CHROOT_EOF
    
    # Copy SaraOS files
    log "Copying SaraOS files..."
    cp -r "$SCRIPT_DIR/../"* "$CHROOT_DIR/opt/sara/" 2>/dev/null || true
    
    # Unmount
    umount "$CHROOT_DIR/dev" 2>/dev/null || true
    umount "$CHROOT_DIR/proc" 2>/dev/null || true
    umount "$CHROOT_DIR/sys" 2>/dev/null || true
    umount "$CHROOT_DIR/run" 2>/dev/null || true
    umount "$MOUNT_DIR" 2>/dev/null || true
    
    # Repack squashfs
    log "Repacking filesystem..."
    mksquashfs "$CHROOT_DIR" "$PROJECT_DIR/filesystem.squashfs" \
        -noappend -comp xz -no-xattrs
    
    # Create ISO
    log "Creating ISO..."
    mkdir -p "$OUTPUT_DIR"
    
    xorriso -as mkisofs \
        -r -V "SaraOS 1.0" \
        -J -joliet-long \
        -isohybrid-mbr /usr/lib/ISOLINUX/isohdpfx.bin \
        -c isolinux/boot.cat \
        -b isolinux/isolinux.bin \
        -no-emul-boot -boot-load-size 4 -boot-info-table \
        -eltorito-alt-boot \
        -e boot/grub/efi.img \
        -no-emul-boot -isohybrid-gpt-basdat \
        -o "$OUTPUT_DIR/$ISO_NAME" \
        "$PROJECT_DIR"
    
    success "ISO created: $OUTPUT_DIR/$ISO_NAME"
}

# Try Cubic first, fallback to manual
if command -v cubic &> /dev/null; then
    log "Using Cubic for ISO build..."
    cubic "$PROJECT_DIR" || build_manual
else
    build_manual
fi

success "SaraOS ISO build complete!"
log "Output: $OUTPUT_DIR/$ISO_NAME"
