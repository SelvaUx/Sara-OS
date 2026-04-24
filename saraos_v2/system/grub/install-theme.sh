#!/bin/bash
# SaraOS GRUB Customization Script
# Run this on the target system to apply GRUB branding

set -e

THEME_DIR="/boot/grub/themes/saraos"
ASSET_DIR="/opt/sara/system/grub"

echo "Installing SaraOS GRUB theme..."

# Create theme directory
mkdir -p "$THEME_DIR"

# Copy theme files
cp "$ASSET_DIR/theme.txt" "$THEME_DIR/"
cp "$ASSET_DIR/saraos_logo.png" "$THEME_DIR/" 2>/dev/null || true

# Create background if not exists
if [ ! -f "$THEME_DIR/background.png" ]; then
    # Generate gradient background using ImageMagick
    if command -v convert &> /dev/null; then
        convert -size 1920x1080 \
            gradient:'#000510-#00152a' \
            "$THEME_DIR/background.png"
    fi
fi

# Update GRUB configuration
GRUB_CONFIG="/etc/default/grub"

# Backup original
cp "$GRUB_CONFIG" "$GRUB_CONFIG.bak"

# Set theme
if grep -q "GRUB_THEME=" "$GRUB_CONFIG"; then
    sed -i "s|GRUB_THEME=.*|GRUB_THEME=\"$THEME_DIR/theme.txt\"|" "$GRUB_CONFIG"
else
    echo "GRUB_THEME=\"$THEME_DIR/theme.txt\"" >> "$GRUB_CONFIG"
fi

# Set resolution
if ! grep -q "GRUB_GFXMODE=" "$GRUB_CONFIG"; then
    echo 'GRUB_GFXMODE="1920x1080,auto"' >> "$GRUB_CONFIG"
fi

# Hide menu by default (SaraOS boots directly)
if grep -q "GRUB_TIMEOUT_STYLE=" "$GRUB_CONFIG"; then
    sed -i 's/GRUB_TIMEOUT_STYLE=.*/GRUB_TIMEOUT_STYLE="hidden"/' "$GRUB_CONFIG"
else
    echo 'GRUB_TIMEOUT_STYLE="hidden"' >> "$GRUB_CONFIG"
fi

# Set timeout to 0 for instant boot
sed -i 's/GRUB_TIMEOUT=.*/GRUB_TIMEOUT=0/' "$GRUB_CONFIG"

# Set SaraOS title
sed -i 's/GRUB_DISTRIBUTOR=.*/GRUB_DISTRIBUTOR="SaraOS"/' "$GRUB_CONFIG"

# Update GRUB
if command -v update-grub &> /dev/null; then
    update-grub
elif command -v grub-mkconfig &> /dev/null; then
    grub-mkconfig -o /boot/grub/grub.cfg
fi

echo "GRUB theme installed successfully!"
echo "Reboot to see the SaraOS boot screen."
