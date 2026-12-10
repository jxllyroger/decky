# db.py - Database layer for Decky
# Single SQLite file at ~/.config/decky/decky.db

import sqlite3
from contextlib import contextmanager
import os
import re

_STD_ENV = frozenset(
    "HOME PATH USER LOGNAME PWD OLDPWD SHELL TERM LANG LC_ALL HOSTNAME TMPDIR "
    "UID EUID PPID IFS PS1 DISPLAY EDITOR RANDOM SECONDS LINENO".split()
)
_USE_RE = re.compile(r"\$\{?([A-Z_][A-Z0-9_]*)")
_ASSIGN_RE = re.compile(r"(?<![\w$])([A-Z_][A-Z0-9_]*)=")


def _uses_bootstrap_vars(command, boot_cmd):
    """True if command uses a variable the pre-script sets (or, when we can't tell
    what it sets, any non-standard variable)."""
    used = set(_USE_RE.findall(command)) - _STD_ENV
    if not used:
        return False
    defined = set(_ASSIGN_RE.findall(boot_cmd)) - _STD_ENV
    return bool(used & defined) if defined else True
_TMPL_VAR_RE = re.compile(r"\{\{(\w+)\}\}")

DB_DIR = os.path.expanduser("~/.config/decky")
DB_PATH = os.path.join(DB_DIR, "decky.db")


class NameExistsError(Exception):
    """Raised when a save would collide with an existing one-liner/recipe name."""


class NameInUseError(Exception):
    """Raised when a name is already used by the *other* kind (one-liner vs recipe).
    The CLI and launcher look names up across both, so they must stay unique."""

@contextmanager
def get_conn():
    """Yield a connection that commits on success, rolls back on error, always closes."""
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def init_db():
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS oneliners (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL UNIQUE,
                command     TEXT NOT NULL,
                category    TEXT DEFAULT '',
                description TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS recipes (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS recipe_oneliners (
                recipe_id   INTEGER REFERENCES recipes(id) ON DELETE CASCADE,
                oneliner_id INTEGER REFERENCES oneliners(id) ON DELETE CASCADE,
                sort_order  INTEGER DEFAULT 0,
                PRIMARY KEY (recipe_id, oneliner_id)
            );

            CREATE TABLE IF NOT EXISTS jumpers (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL UNIQUE,
                host        TEXT NOT NULL,
                timeout     TEXT DEFAULT '2h',
                remote_cmd  TEXT DEFAULT 'ssh',
                login_rc    INTEGER DEFAULT 1,
                enabled     INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT
            );
        """)
        defaults = [
            # App
            ("hotkey",          "<ctrl>+k"),
            ("autostart",       "false"),
            ("terminal",          ""),
            ("github_repo",       "jxllyroger/decky"),
            # Bootstrap
            ("bootstrap_enabled", "false"),
            ("bootstrap_script",  ""),
            ("bootstrap_smart",   "true"),
            # Jumper
            ("jumper_enabled",    "false"),
            ("jumper_name",       "decky"),
            ("jumper_host",       "bastion"),
            ("jumper_timeout",    "2h"),
            ("jumper_remote_cmd", "ssh"),
        ]
        for key, value in defaults:
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, value)
            )

    # Seed the default library once. Without the flag, deleting every one-liner
    # would bring the defaults back on the next start.
    if get_setting("library_seeded") != "true":
        with get_conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM oneliners").fetchone()[0]
        default_lib = os.path.join(os.path.dirname(__file__), "default_library.json")
        if count == 0 and os.path.exists(default_lib):
            import_data(default_lib)
        save_setting("library_seeded", "true")

    if get_setting("jumpers_migrated") != "true":
        if get_setting("jumper_enabled") == "true":
            legacy_name = (get_setting("jumper_name") or "decky").strip()
            legacy_host = (get_setting("jumper_host") or "bastion").strip()
            legacy_timeout = (get_setting("jumper_timeout") or "2h").strip()
            legacy_rcmd = (get_setting("jumper_remote_cmd") or "ssh").strip()
            legacy_login = 1 if (get_setting("jumper_login_rc") or "true") == "true" else 0
            if legacy_name and not jumper_exists(legacy_name):
                save_jumper(legacy_name, legacy_host, legacy_timeout, legacy_rcmd, legacy_login, 1)
        save_setting("jumpers_migrated", "true")

# --- One Liners ---
def get_oneliners():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM oneliners ORDER BY category, name")]

def oneliner_exists(name):
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM oneliners WHERE name=?", (name,)).fetchone() is not None

def recipes_using(name):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT r.name FROM recipes r "
            "JOIN recipe_oneliners ro ON r.id = ro.recipe_id "
            "JOIN oneliners o ON o.id = ro.oneliner_id "
            "WHERE o.name=? ORDER BY r.name",
            (name,)
        ).fetchall()
        return [r["name"] for r in rows]

def save_oneliner(name, command, category="", description="", original_name=None, overwrite=False):
    if name != original_name and recipe_exists(name):
        raise NameInUseError(f"'{name}' is already used by a recipe. One-liners and recipes share one namespace.")
    # Adding onto a taken name needs overwrite=True; renaming onto one is never allowed.
    if name != original_name and oneliner_exists(name):
        if original_name is not None or not overwrite:
            raise NameExistsError(name)
    with get_conn() as conn:
        if original_name and original_name != name:
            conn.execute(
                "UPDATE oneliners SET name=?, command=?, category=?, description=? WHERE name=?",
                (name, command, category, description, original_name)
            )
            conn.execute(
                "UPDATE settings SET value=? WHERE key='bootstrap_script' AND value=?",
                (name, original_name)
            )
        else:
            conn.execute(
                "INSERT INTO oneliners (name, command, category, description) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET command=excluded.command, category=excluded.category, description=excluded.description",
                (name, command, category, description)
            )

def delete_oneliner(name):
    with get_conn() as conn:
        conn.execute("DELETE FROM oneliners WHERE name=?", (name,))
        # don't leave the bootstrap setting pointing at a one-liner that is gone
        conn.execute("UPDATE settings SET value='' WHERE key='bootstrap_script' AND value=?", (name,))

# --- Recipes ---
def get_recipes():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT r.id, r.name, o.name AS oneliner_name "
            "FROM recipes r "
            "LEFT JOIN recipe_oneliners ro ON r.id = ro.recipe_id "
            "LEFT JOIN oneliners o ON o.id = ro.oneliner_id "
            "ORDER BY r.name, ro.sort_order"
        ).fetchall()
        recipes_map = {}
        for r in rows:
            rid = r["id"]
            if rid not in recipes_map:
                recipes_map[rid] = {"id": rid, "name": r["name"], "oneliners": []}
            if r["oneliner_name"]:
                recipes_map[rid]["oneliners"].append(r["oneliner_name"])
        return list(recipes_map.values())

def recipe_exists(name):
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM recipes WHERE name=?", (name,)).fetchone() is not None

def save_recipe(name, oneliner_names, original_name=None, overwrite=False):
    if name != original_name and oneliner_exists(name):
        raise NameInUseError(f"'{name}' is already used by a one-liner. One-liners and recipes share one namespace.")
    if name != original_name and recipe_exists(name):
        if original_name is not None or not overwrite:
            raise NameExistsError(name)
    with get_conn() as conn:
        if original_name and original_name != name:
            conn.execute("UPDATE recipes SET name=? WHERE name=?", (name, original_name))
        else:
            conn.execute(
                "INSERT INTO recipes (name) VALUES (?) ON CONFLICT(name) DO NOTHING",
                (name,)
            )
        recipe_id = conn.execute("SELECT id FROM recipes WHERE name=?", (name,)).fetchone()["id"]
        conn.execute("DELETE FROM recipe_oneliners WHERE recipe_id=?", (recipe_id,))
        for i, oneliner_name in enumerate(oneliner_names):
            oneliner = conn.execute("SELECT id FROM oneliners WHERE name=?", (oneliner_name,)).fetchone()
            if oneliner:
                conn.execute(
                    "INSERT INTO recipe_oneliners (recipe_id, oneliner_id, sort_order) VALUES (?, ?, ?)",
                    (recipe_id, oneliner["id"], i)
                )

def delete_recipe(name):
    with get_conn() as conn:
        conn.execute("DELETE FROM recipes WHERE name=?", (name,))

# --- Jumpers ---
def get_jumpers():
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM jumpers ORDER BY name")]

def jumper_exists(name):
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM jumpers WHERE name=?", (name,)).fetchone() is not None

def save_jumper(name, host, timeout="2h", remote_cmd="ssh", login_rc=1, enabled=1, original_name=None):
    if name != original_name and jumper_exists(name):
        raise NameExistsError(name)
    with get_conn() as conn:
        if original_name and original_name != name:
            conn.execute(
                "UPDATE jumpers SET name=?, host=?, timeout=?, remote_cmd=?, login_rc=?, enabled=? WHERE name=?",
                (name, host, timeout, remote_cmd, int(bool(login_rc)), int(bool(enabled)), original_name)
            )
        else:
            conn.execute(
                "INSERT INTO jumpers (name, host, timeout, remote_cmd, login_rc, enabled) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET host=excluded.host, timeout=excluded.timeout, "
                "remote_cmd=excluded.remote_cmd, login_rc=excluded.login_rc, enabled=excluded.enabled",
                (name, host, timeout, remote_cmd, int(bool(login_rc)), int(bool(enabled)))
            )

def delete_jumper(name):
    with get_conn() as conn:
        conn.execute("DELETE FROM jumpers WHERE name=?", (name,))

# --- Settings ---
def get_setting(key):
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

def save_setting(key, value):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value)
        )


# --- Export / Import ---
def export_data(path):
    """Export all oneliners, recipes, and jumpers to a JSON file."""
    import json
    data = {
        "oneliners": get_oneliners(),
        "recipes": get_recipes(),
        "jumpers": get_jumpers()
    }
    with open(path, 'w') as f:
        json.dump(data, f, indent=4)

def import_data(path, overwrite=False):
    """Import oneliners, recipes, and jumpers from JSON. Existing names are skipped unless
    overwrite=True. Returns (imported, skipped)."""
    import json
    with open(path) as f:
        data = json.load(f)
    added = skipped = 0
    for ol in data.get("oneliners", []):
        if (oneliner_exists(ol["name"]) and not overwrite) or recipe_exists(ol["name"]):
            skipped += 1
            continue
        save_oneliner(ol["name"], ol["command"], ol.get("category", ""),
                      ol.get("description", ""), overwrite=True)
        added += 1
    for r in data.get("recipes", []):
        if (recipe_exists(r["name"]) and not overwrite) or oneliner_exists(r["name"]):
            skipped += 1
            continue
        save_recipe(r["name"], r.get("oneliners", []), overwrite=True)
        added += 1
    for j in data.get("jumpers", []):
        if jumper_exists(j["name"]) and not overwrite:
            skipped += 1
            continue
        save_jumper(
            j["name"],
            j["host"],
            j.get("timeout", "2h"),
            j.get("remote_cmd", "ssh"),
            j.get("login_rc", 1),
            j.get("enabled", 1),
        )
        added += 1
    if data.get("jumpers"):
        from decky.jumper import sync_jumpers
        sync_jumpers()
    return added, skipped


def apply_bootstrap(command):
    """Prepend configured bootstrap one-liner when enabled and applicable."""
    if get_setting("bootstrap_enabled") != "true":
        return command
    script_name = (get_setting("bootstrap_script") or "").strip()
    if not script_name:
        return command

    with get_conn() as conn:
        row = conn.execute("SELECT command FROM oneliners WHERE name=?", (script_name,)).fetchone()
    if not row or not row["command"].strip():
        return command

    boot_cmd = row["command"].strip()
    if command.lstrip().startswith(boot_cmd):
        return command

    smart = (get_setting("bootstrap_smart") or "true") == "true"
    if smart and not _uses_bootstrap_vars(command, boot_cmd):
        return command
    return f"{boot_cmd}\n{command}"

def resolve_command(name, var_args=None):
    """Resolve a recipe or one-liner, apply bootstrap, and prompt for {{VAR}} placeholders."""
    var_args = list(var_args or [])
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT o.name, o.command FROM oneliners o "
            "JOIN recipe_oneliners ro ON o.id = ro.oneliner_id "
            "JOIN recipes r ON r.id = ro.recipe_id "
            "WHERE r.name = ? ORDER BY ro.sort_order",
            (name,)
        ).fetchall()

        if rows:
            steps = []
            for r in rows:
                safe_lbl = r["name"].replace("'", "'\\''")
                steps.append("printf '\\n=== %s ===\\n' '" + safe_lbl + "'" + chr(10) + r['command'])
            cmd = "\n".join(steps)
        else:
            row = conn.execute("SELECT command FROM oneliners WHERE name = ?", (name,)).fetchone()
            if not row:
                return None
            cmd = row["command"]

    cmd = apply_bootstrap(cmd)
    vars_found = list(dict.fromkeys(_TMPL_VAR_RE.findall(cmd)))
    for i, var in enumerate(vars_found):
        if i < len(var_args):
            val = var_args[i]
        else:
            with open("/dev/tty", "r") as tty_in, open("/dev/tty", "w") as tty_out:
                tty_out.write(f"{var}: ")
                tty_out.flush()
                val = tty_in.readline().rstrip("\r\n")
        cmd = cmd.replace("{{" + var + "}}", val)
    return cmd
