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
for pkg in python3 sqlite3 wmctrl xdotool git; do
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
echo "[2/4] Checking Python dependencies..."
if python3 -c 'import pynput' &>/dev/null; then
    echo "  pynput already installed."
elif apt-cache show python3-pynput &>/dev/null; then
    sudo apt install -y python3-pynput
else
    pip install pynput --break-system-packages -q
fi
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
cp "$DECKY_SRC/main.py" "$DECKY_DEST/"
rm -rf "$DECKY_DEST/decky"   # drop files removed upstream instead of merging over them
cp -r "$DECKY_SRC/decky" "$DECKY_DEST/"
find "$DECKY_DEST/decky" -name __pycache__ -type d -prune -exec rm -rf {} +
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
Categories=Utility;System;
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
cat > "$BASHRC_D/deck" << 'DECK'
deck() { python3 "$HOME/.local/share/decky/decky/cli.py" "$@"; }
_deck_completions() {
    local idx=1
    [[ "${COMP_WORDS[1]}" == @* ]] && idx=2
    [ "$COMP_CWORD" -ne "$idx" ] && return
    local cur="${COMP_WORDS[COMP_CWORD]}"
    local before_cursor="${COMP_LINE:0:COMP_POINT}"
    local names=$(sqlite3 "$HOME/.config/decky/decky.db" "SELECT name FROM oneliners UNION SELECT name FROM recipes ORDER BY name" 2>/dev/null)
    local IFS=$'\n'
    COMPREPLY=( $(compgen -W "${names}" -- "${cur}") )
    if [[ ! "$before_cursor" =~ [\"'][^\"']*$ ]]; then
        COMPREPLY=("${COMPREPLY[@]// /\\ }")
    fi
}
complete -F _deck_completions deck
DECK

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
read -p "Start Decky now? [y/N] " answer || answer=""
if [[ "$answer" =~ ^[Yy]$ ]]; then
    nohup python3 "$DECKY_DEST/main.py" &>/dev/null &
    echo "Decky started. Look for the tray icon."
fi
