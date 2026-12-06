# terminal.py - Terminal emulator detection

import os
import shutil

KNOWN_TERMINALS = [
    "guake", "xterm", "gnome-terminal", "xfce4-terminal",
    "konsole", "tilix", "alacritty", "kitty", "terminator",
]


def detect_terminal():
    env_terminal = os.environ.get("TERMINAL")
    if env_terminal and shutil.which(env_terminal):
        return env_terminal
    for term in KNOWN_TERMINALS:
        if shutil.which(term):
            return term
    return ""
