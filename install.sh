#!/usr/bin/env bash
# Decky Installer (works across Linux distros)
#
# Supported package managers: apt, dnf, yum, pacman, zypper, apk, xbps.
# Anything else: install the dependencies by hand and run with --no-deps.

set -e

DECKY_SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DECKY_DEST="$HOME/.local/share/decky"
BASHRC_D="$HOME/.bashrc.d"

SKIP_DEPS=0
for arg in "$@"; do
    case "$arg" in
        --no-deps) SKIP_DEPS=1 ;;
        -h|--help)
            echo "Usage: ./install.sh [--no-deps]"
            echo "  --no-deps   Skip dependency installation (NixOS, immutable distros, manual setups)"
            exit 0 ;;
        *) echo "Unknown option: $arg (try --help)"; exit 1 ;;
    esac
done

echo "=== Decky Installer ==="
echo ""

# ---------------------------------------------------------------------------
# Distro helpers
# ---------------------------------------------------------------------------

detect_pm() {
    local c
    for c in apt-get dnf yum pacman zypper apk xbps-install; do
        if command -v "$c" &>/dev/null; then
            case "$c" in
                apt-get)      echo apt ;;
                xbps-install) echo xbps ;;
                *)            echo "$c" ;;
            esac
            return
        fi
    done
}

if [ "$(id -u)" -eq 0 ]; then
    SUDO=""
elif command -v sudo &>/dev/null; then
    SUDO="sudo"
elif command -v doas &>/dev/null; then
    SUDO="doas"
else
    SUDO=""
fi

PM="$(detect_pm)"

# Logical dependency -> distro package name(s). Prints nothing when unknown.
#   python3 sqlite wmctrl xdotool git gtk rsvg pip pynput build
pkg_name() {
    case "$1" in
        wmctrl|xdotool|git) echo "$1"; return ;;
    esac
    case "$PM" in
        apt)
            case "$1" in
                python3) echo python3 ;;
                sqlite)  echo sqlite3 ;;
                gtk)     echo python3-gi gir1.2-gtk-3.0 ;;
                rsvg)    echo librsvg2-common ;;
                pip)     echo python3-pip ;;
                pynput)  echo python3-pynput ;;
                build)   echo build-essential python3-dev ;;
            esac ;;
        dnf|yum)
            case "$1" in
                python3) echo python3 ;;
                sqlite)  echo sqlite ;;
                gtk)     echo python3-gobject gtk3 ;;
                rsvg)    echo librsvg2 ;;
                pip)     echo python3-pip ;;
                pynput)  echo python3-pynput ;;
                build)   echo gcc python3-devel kernel-headers ;;
            esac ;;
        pacman)
            case "$1" in
                python3) echo python ;;
                sqlite)  echo sqlite ;;
                gtk)     echo python-gobject gtk3 ;;
                rsvg)    echo librsvg ;;
                pip)     echo python-pip ;;
                pynput)  echo python-pynput ;;
                build)   echo base-devel ;;
            esac ;;
        zypper)
            case "$1" in
                python3) echo python3 ;;
                sqlite)  echo sqlite3 ;;
                gtk)     echo python3-gobject python3-gobject-Gdk typelib-1_0-Gtk-3_0 ;;
                rsvg)    echo gdk-pixbuf-loader-rsvg ;;
                pip)     echo python3-pip ;;
                build)   echo gcc python3-devel linux-glibc-devel ;;
            esac ;;
        apk)
            case "$1" in
                python3) echo python3 ;;
                sqlite)  echo sqlite ;;
                gtk)     echo py3-gobject3 gtk+3.0 ;;
                rsvg)    echo librsvg ;;
                pip)     echo py3-pip ;;
                build)   echo build-base python3-dev linux-headers ;;
            esac ;;
        xbps)
            case "$1" in
                python3) echo python3 ;;
                sqlite)  echo sqlite ;;
                gtk)     echo python3-gobject gtk+3 ;;
                rsvg)    echo librsvg ;;
                pip)     echo python3-pip ;;
                build)   echo base-devel python3-devel linux-headers ;;
            esac ;;
    esac
}

pm_install() {
    case "$PM" in
        apt)    $SUDO apt-get install -y "$@" || { $SUDO apt-get update && $SUDO apt-get install -y "$@"; } ;;
        dnf)    $SUDO dnf install -y "$@" ;;
        yum)    $SUDO yum install -y "$@" ;;
        pacman) $SUDO pacman -S --needed --noconfirm "$@" ;;
        zypper) $SUDO zypper --non-interactive install "$@" ;;
        apk)    $SUDO apk add "$@" ;;
        xbps)   $SUDO xbps-install -Sy "$@" ;;
        *)      return 1 ;;
    esac
}

# install_pkgs <logical-name>...  (returns non-zero if nothing could be installed)
install_pkgs() {
    local pkgs=() l p
    if [ -z "$PM" ]; then return 1; fi
    if [ "$(id -u)" -ne 0 ] && [ -z "$SUDO" ]; then
        echo "  Root access is needed to install packages, but neither sudo nor doas was found."
        return 1
    fi
    for l in "$@"; do
        for p in $(pkg_name "$l"); do pkgs+=("$p"); done
    done
    if [ ${#pkgs[@]} -eq 0 ]; then return 1; fi
    pm_install "${pkgs[@]}"
}

# Functional checks: they test what Decky needs, not what a package database says.
have_gtk() {
    python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' &>/dev/null
}
have_svg() {
    python3 - &>/dev/null <<'PY'
import sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
sys.exit(0 if any(f.get_name() == "svg" for f in GdkPixbuf.Pixbuf.get_formats()) else 1)
PY
}
have_pynput() {
    # find_spec avoids importing pynput, which fails without a running X display
    python3 -c 'import importlib.util, sys; sys.exit(0 if importlib.util.find_spec("pynput") else 1)' &>/dev/null
}

pip_install_pynput() {
    local flags
    # Plain --user first; newer distros (PEP 668) also need --break-system-packages,
    # which older pip versions don't understand, hence the order.
    for flags in "--user" "--user --break-system-packages"; do
        if python3 -m pip install $flags -q pynput 2>/dev/null; then return 0; fi
    done
    return 1
}

enable_epel() {
    # wmctrl and xdotool live in EPEL on RHEL, Alma and Rocky
    if rpm -q epel-release &>/dev/null; then return 1; fi
    echo "  On RHEL-family distros, wmctrl and xdotool come from EPEL."
    local a=""
    read -p "  Install epel-release and retry? [y/N] " a || a=""
    [[ "$a" =~ ^[Yy]$ ]] || return 1
    pm_install epel-release
}

die_deps() {
    echo ""
    echo "Could not install everything automatically."
    echo "Decky needs these (names vary by distro):"
    echo "  - python3, with pip"
    echo "  - GTK 3 and its Python bindings (PyGObject / python3-gi)"
    echo "  - an SVG loader for gdk-pixbuf (librsvg)"
    echo "  - sqlite3 command line tool, wmctrl, xdotool, git"
    echo "  - pynput (optional: only the global hotkey needs it)"
    echo ""
    echo "Install those yourself, then re-run:  ./install.sh --no-deps"
    echo "(On Alma/Rocky/RHEL you may also need EPEL and: dnf config-manager --set-enabled crb)"
    exit 1
}

# ---------------------------------------------------------------------------
# [1/4] System packages
# ---------------------------------------------------------------------------
echo "[1/4] Checking system packages..."
if [ "$SKIP_DEPS" -eq 1 ]; then
    echo "  Skipped (--no-deps)."
else
    [ -n "$PM" ] && echo "  Package manager: $PM" || echo "  No supported package manager found."

    need=()
    command -v sqlite3 &>/dev/null || need+=(sqlite)
    command -v wmctrl  &>/dev/null || need+=(wmctrl)
    command -v xdotool &>/dev/null || need+=(xdotool)
    command -v git     &>/dev/null || need+=(git)
    if ! command -v python3 &>/dev/null; then
        need+=(python3 gtk rsvg)
    else
        have_gtk || need+=(gtk)
        have_svg || need+=(rsvg)
    fi

    if [ ${#need[@]} -eq 0 ]; then
        echo "  All system packages present."
    else
        echo "  Missing: ${need[*]}"
        if ! install_pkgs "${need[@]}"; then
            ok=0
            if [[ "$PM" == dnf || "$PM" == yum ]] && enable_epel; then
                install_pkgs "${need[@]}" && ok=1
            fi
            [ "$ok" -eq 1 ] || die_deps
        fi
        # Verify, so a partial install doesn't surface later as a cryptic traceback
        if ! command -v python3 &>/dev/null || ! have_gtk; then
            echo "  Python GTK 3 bindings still not importable."
            die_deps
        fi
        have_svg || echo "  Warning: no SVG loader for gdk-pixbuf; the Decky logo may not render."
    fi
fi

# ---------------------------------------------------------------------------
# [2/4] Python dependencies
# ---------------------------------------------------------------------------
echo ""
echo "[2/4] Checking Python dependencies..."
if [ "$SKIP_DEPS" -eq 1 ]; then
    echo "  Skipped (--no-deps)."
elif have_pynput; then
    echo "  pynput already installed."
else
    ok=0
    # 1) distro package, if the distro ships one
    if [ -n "$(pkg_name pynput)" ] && install_pkgs pynput >/dev/null 2>&1 && have_pynput; then
        ok=1
    fi
    # 2) pip --user
    if [ "$ok" -eq 0 ]; then
        if ! python3 -m pip --version &>/dev/null; then
            install_pkgs pip || true
        fi
        if pip_install_pynput; then
            ok=1
        elif [ -n "$PM" ]; then
            echo "  Installing build tools (pynput pulls in evdev, which compiles from source)..."
            install_pkgs build || true
            if pip_install_pynput; then ok=1; fi
        fi
    fi
    if [ "$ok" -eq 1 ]; then
        echo "  Done."
    else
        echo "  Warning: could not install pynput. Decky will still run, but the global hotkey"
        echo "  won't work. Left-clicking the tray icon still opens the launcher."
        echo "  Try manually:  python3 -m pip install --user pynput"
    fi
fi

# ---------------------------------------------------------------------------
# [3/4] Install Decky app
# ---------------------------------------------------------------------------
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
#!/bin/sh
nohup python3 "$DECKY_DEST/main.py" >/dev/null 2>&1 &
WRAPPER
chmod +x "$BIN_DIR/decky"
echo "  Done."

# ---------------------------------------------------------------------------
# [4/4] ~/.bashrc.d + deck CLI helper
# ---------------------------------------------------------------------------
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

if ! grep -qs "bashrc.d" ~/.bashrc; then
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
if [ "$(echo "${XDG_SESSION_TYPE:-}" | tr '[:upper:]' '[:lower:]')" = "wayland" ]; then
    echo "  Note: Wayland session detected. Global hotkeys, window focus and auto-typing"
    echo "        may not work; an X11 session is more reliable."
fi
if [[ "${XDG_CURRENT_DESKTOP:-}" == *GNOME* ]]; then
    echo "  Note: GNOME has no system tray by default. Install the AppIndicator/KStatusNotifierItem"
    echo "        shell extension to see Decky's tray icon."
fi
echo ""
echo "Open Settings in Decky to configure your Jumper and enable autostart."
echo ""
read -p "Start Decky now? [y/N] " answer || answer=""
if [[ "$answer" =~ ^[Yy]$ ]]; then
    nohup python3 "$DECKY_DEST/main.py" &>/dev/null &
    echo "Decky started. Look for the tray icon."
fi
