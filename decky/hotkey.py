# hotkey.py - Hotkey string normalisation and validation (pynput GlobalHotKeys format)

import re

_ALIASES = {
    "control": "ctrl", "ctl": "ctrl",
    "super": "cmd", "win": "cmd", "windows": "cmd", "meta": "cmd",
    "option": "alt", "escape": "esc", "return": "enter",
}
_MODIFIERS = {
    "<ctrl>", "<ctrl_l>", "<ctrl_r>", "<alt>", "<alt_l>", "<alt_r>", "<alt_gr>",
    "<cmd>", "<cmd_l>", "<cmd_r>",
}


def normalize_hotkey(hotkey):
    """Turn 'Ctrl+Alt+K', '<ctrl><alt>k' or '<ctrl>+<alt>+k' into '<ctrl>+<alt>+k'."""
    tokens = re.findall(r"<[^>]+>|[^<>+\s]+", (hotkey or "").strip())
    out = []
    for tok in tokens:
        name = tok.strip("<>").strip().lower()
        if not name:
            continue
        name = _ALIASES.get(name, name)
        out.append(f"<{name}>" if len(name) > 1 else name)
    return "+".join(out)


def validate_hotkey(hotkey):
    """Return an error message, or None if the hotkey is fine (or can't be checked)."""
    norm = normalize_hotkey(hotkey)
    if not norm:
        return "Hotkey is empty."
    parts = norm.split("+")
    if not any(p in _MODIFIERS or re.fullmatch(r"<f\d+>", p) for p in parts):
        return ("Include <ctrl>, <alt> or <cmd> (or use an F-key) so the hotkey "
                "doesn't fire while you type.")
    try:
        from pynput import keyboard
    except Exception:
        return None  # can't check here; the listener will report real problems
    try:
        keyboard.HotKey.parse(norm)
    except Exception as e:
        return f"'{hotkey}' is not a valid hotkey ({e})."
    return None
