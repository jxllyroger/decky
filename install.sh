#!/bin/bash
# Decky Installer

set -e

DECKY_SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DECKY_DEST="$HOME/.local/share/decky"
BASHRC_D="$HOME/.bashrc.d"

echo "=== Decky Installer ==="
echo ""

# --- System packages ---
echo "[1/4] Checking system packages..."
MISSING=()
for pkg in python3 sqlite3 wmctrl xdotool; do
    command -v $pkg &>/dev/null || MISSING+=($pkg)
done
for pkg in librsvg2-common python3-gi gir1.2-gtk-3.0 python3-pip; do
    dpkg -s "$pkg" &>/dev/null || MISSING+=("$pkg")
done

if [ ${#MISSING[@]} -gt 0 ]; then
    echo "  Installing: ${MISSING[*]}"
    sudo apt install -y "${MISSING[@]}"
else
    echo "  All system packages present."
fi

# --- Python dependencies ---
echo ""
echo "[2/4] Installing Python dependencies..."
pip install pynput --break-system-packages -q
echo "  Done."

# --- Install Decky app ---
echo ""
echo "[3/4] Installing Decky to $DECKY_DEST..."
if pgrep -f "$DECKY_DEST/main.py" &>/dev/null; then
    echo "  Stopping running Decky instance..."
    pkill -f "$DECKY_DEST/main.py" || true
    sleep 0.3
fi
mkdir -p "$DECKY_DEST"
cp -r "$DECKY_SRC/main.py" "$DECKY_DEST/"
cp -r "$DECKY_SRC/decky" "$DECKY_DEST/"
if [ -f "$DECKY_SRC/VERSION" ]; then cp -f "$DECKY_SRC/VERSION" "$DECKY_DEST/VERSION"; fi

# Install XDG icon and .desktop entry
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
APP_DIR="$HOME/.local/share/applications"
mkdir -p "$ICON_DIR" "$APP_DIR"
cp "$DECKY_DEST/decky/decky.svg" "$ICON_DIR/decky.svg"
command -v gtk-update-icon-cache &>/dev/null && gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" &>/dev/null || true

cat > "$APP_DIR/decky.desktop" << DESKTOP
[Desktop Entry]
Type=Application
Name=Decky
Comment=Decky SSH and command manager
Exec=python3 $DECKY_DEST/main.py
Icon=decky
Terminal=false
Categories=Utility;System;TerminalEmulator;
DESKTOP

# Install ~/.local/bin/decky wrapper
BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/decky" << WRAPPER
#!/bin/bash
nohup python3 "$DECKY_DEST/main.py" &>/dev/null &
WRAPPER
chmod +x "$BIN_DIR/decky"
echo "  Done."

# --- Ensure ~/.bashrc sources ~/.bashrc.d ---
echo ""
echo "[4/4] Checking ~/.bashrc..."
mkdir -p "$BASHRC_D"

# Install standalone `deck` CLI helper into ~/.bashrc.d/deck
echo "ZGVjaygpIHsgcHl0aG9uMyAiJEhPTUUvLmxvY2FsL3NoYXJlL2RlY2t5L2RlY2t5L2NsaS5weSIgIiRAIjsgfQpfZGVja19jb21wbGV0aW9ucygpIHsKICAgIGxvY2FsIGlkeD0xCiAgICBbWyAiJHtDT01QX1dPUkRTWzFdfSIgPT0gQCogXV0gJiYgaWR4PTIKICAgIFsgIiRDT01QX0NXT1JEIiAtbmUgIiRpZHgiIF0gJiYgcmV0dXJuCiAgICBsb2NhbCBjdXI9IiR7Q09NUF9XT1JEU1tDT01QX0NXT1JEXX0iCiAgICBsb2NhbCBiZWZvcmVfY3Vyc29yPSIke0NPTVBfTElORTowOkNPTVBfUE9JTlR9IgogICAgbG9jYWwgbmFtZXM9JChzcWxpdGUzICIkSE9NRS8uY29uZmlnL2RlY2t5L2RlY2t5LmRiIiAiU0VMRUNUIG5hbWUgRlJPTSBvbmVsaW5lcnMgVU5JT04gU0VMRUNUIG5hbWUgRlJPTSByZWNpcGVzIE9SREVSIEJZIG5hbWUiIDI+L2Rldi9udWxsKQogICAgbG9jYWwgSUZTPSQnXG4nCiAgICBDT01QUkVQTFk9KCAkKGNvbXBnZW4gLVcgIiR7bmFtZXN9IiAtLSAiJHtjdXJ9IikgKQogICAgaWYgW1sgISAiJGJlZm9yZV9jdXJzb3IiID1+IFtcIiddW15cIiddKiQgXV07IHRoZW4KICAgICAgICBDT01QUkVQTFk9KCIke0NPTVBSRVBMWVtAXS8vIC9cXCB9IikKICAgIGZpCn0KY29tcGxldGUgLUYgX2RlY2tfY29tcGxldGlvbnMgZGVjawo=" | base64 -d > "$BASHRC_D/deck"

if ! grep -q "bashrc.d" ~/.bashrc; then
    cat >> ~/.bashrc << 'BASHRC'

# Source ~/.bashrc.d
if [ -d ~/.bashrc.d ]; then
    for rc in ~/.bashrc.d/*; do
        if [ -f "$rc" ]; then
            . "$rc"
        fi
    done
fi
BASHRC
    echo "  Added ~/.bashrc.d sourcing to ~/.bashrc"
else
    echo "  ~/.bashrc already sources ~/.bashrc.d"
fi

echo ""
echo "=== Installation complete ==="
echo ""
# LOCAL_BIN_CHECK
echo "Start Decky:"
echo "  decky   (or launch Decky from your application menu)"
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    echo "  Note: Add ~/.local/bin to your PATH to run 'decky' from any terminal."
fi
echo ""
echo "Open Settings in Decky to configure your Jumper and enable autostart."
echo ""
read -p "Start Decky now? [y/N] " answer
if [[ "$answer" =~ ^[Yy]$ ]]; then
    nohup python3 "$DECKY_DEST/main.py" &>/dev/null &
    echo "Decky started. Look for the tray icon."
fi
