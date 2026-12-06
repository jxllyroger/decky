#!/usr/bin/env python3
import base64
import os
import json
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from decky.db import DB_PATH, get_setting, resolve_command

MAX_RC_B64 = 100_000  # stay well under the ~128 KB per-argument kernel limit


def _build_remote_rc(conn):
    """Generate a self-contained bash rc payload providing deck() + tab-completion in remote shells."""
    oneliners = dict(conn.execute("SELECT name, command FROM oneliners").fetchall())
    recipes = {}
    for rname, oname in conn.execute(
        "SELECT r.name, o.name FROM recipes r "
        "JOIN recipe_oneliners ro ON r.id = ro.recipe_id "
        "JOIN oneliners o ON o.id = ro.oneliner_id "
        "ORDER BY r.name, ro.sort_order"
    ):
        recipes.setdefault(rname, []).append(oname)

    boot_cmd = ""
    if get_setting("bootstrap_enabled") == "true":
        b_name = (get_setting("bootstrap_script") or "").strip()
        if b_name and b_name in oneliners:
            boot_cmd = oneliners[b_name].strip()

    lib_json = json.dumps({"oneliners": oneliners, "recipes": recipes})
    all_names = "\n".join(sorted(set(list(oneliners.keys()) + list(recipes.keys()))))

    return rf"""[ -f ~/.bashrc ] && source ~/.bashrc
{boot_cmd}
export _DECKY_LIB_B64='{base64.b64encode(lib_json.encode()).decode()}'
export _DECKY_NAMES_B64='{base64.b64encode(all_names.encode()).decode()}'

deck() {{
    if [ $# -eq 0 ]; then
        python3 -c 'import base64, json, os; d=json.loads(base64.b64decode(os.environ["_DECKY_LIB_B64"])); print("=== One Liners ==="); [print(" ", k) for k in sorted(d["oneliners"])]; print("\n=== Recipes ==="); [print(" ", k) for k in sorted(d["recipes"])]'
        return 0
    fi
    local payload
    payload=$(python3 - "$@" << 'PY'
import base64, json, os, re, sys
d = json.loads(base64.b64decode(os.environ["_DECKY_LIB_B64"]))
sname, vargs = sys.argv[1], sys.argv[2:]
if sname in d["recipes"]:
    steps = []
    for oname in d["recipes"][sname]:
        if oname in d["oneliners"]:
            lbl = oname.replace("'", "'\\''")
            steps.append("printf '\\n=== %s ===\\n' '" + lbl + "'" + chr(10) + d['oneliners'][oname])
    cmd = "\n".join(steps)
elif sname in d["oneliners"]:
    cmd = d["oneliners"][sname]
else:
    print(f"Error: '{{sname}}' not found.", file=sys.stderr)
    sys.exit(1)

for i, var in enumerate(dict.fromkeys(re.findall(r"\{{\{{(\w+)\}}\}}", cmd))):
    if i < len(vargs):
        val = vargs[i]
    else:
        with open("/dev/tty", "r") as ti, open("/dev/tty", "w") as to:
            to.write(f"{{var}}: "); to.flush()
            val = ti.readline().rstrip("\r\n")
    cmd = cmd.replace("{{{{" + var + "}}}}", val)
print(cmd)
PY
) || return $?
    eval "$payload"
}}

_deck_completions() {{
    [ "$COMP_CWORD" -ne 1 ] && return
    local cur="${{COMP_WORDS[COMP_CWORD]}}"
    local before_cursor="${{COMP_LINE:0:COMP_POINT}}"
    local names=$(printf '%s' "$_DECKY_NAMES_B64" | base64 -d)
    local IFS=$'\n'
    COMPREPLY=( $(compgen -W "${{names}}" -- "${{cur}}") )
    if [[ ! "$before_cursor" =~ [\"'][^\"']*$ ]]; then
        COMPREPLY=("${{COMPREPLY[@]// /\\ }}")
    fi
}}
complete -F _deck_completions deck
"""


def _login_rc_b64():
    """Return (b64, note). b64 is None when login injection is off or the library is too big;
    note is a message for stderr in the too-big case."""
    if (get_setting("jumper_login_rc") or "true") != "true":
        return None, None
    conn = sqlite3.connect(DB_PATH)
    try:
        b64 = base64.b64encode(_build_remote_rc(conn).encode()).decode()
    finally:
        conn.close()
    if len(b64) > MAX_RC_B64:
        return None, (f"decky: library too large to inject ({len(b64) // 1024} KB, limit "
                      f"{MAX_RC_B64 // 1024} KB) - starting a plain shell.")
    return b64, None


def main():
    if not os.path.exists(DB_PATH):
        print(f"Error: Decky database not found at {DB_PATH}. Launch Decky once to initialize.")
        sys.exit(1)

    args = sys.argv[1:]

    # Used by the jumper: print the login rcfile as base64 (exit 3 = disabled, 4 = too large)
    if args and args[0] == "--rc-b64":
        b64, note = _login_rc_b64()
        if note:
            print(note, file=sys.stderr)
            sys.exit(4)
        if b64 is None:
            sys.exit(3)
        print(b64)
        return

    target = None
    if args and args[0].startswith("@"):
        target = args.pop(0)[1:]

    if not args and target:
        rc_b64, note = _login_rc_b64()
        if note:
            print(note, file=sys.stderr)
        if rc_b64 is None:  # disabled in Settings, or too large for one ssh argument
            os.execvp("ssh", ["ssh", "-t", target])
        os.execvp("ssh", ["ssh", "-t", target, f"bash -c 'exec bash --rcfile <(echo {rc_b64} | base64 -d)'"])

    if not args:
        conn = sqlite3.connect(DB_PATH)
        print("=== One Liners ===")
        for name, cat, desc in conn.execute("SELECT name, category, description FROM oneliners ORDER BY category, name"):
            print(f"  {name:<22} {cat:<15} {desc or ''}")
        print("\n=== Recipes ===")
        for (name,) in conn.execute("SELECT name FROM recipes ORDER BY name"):
            print(f"  {name}")
        print("\nUsage: deck [@ssh-host] <oneliner|recipe> [args...]")
        return

    sname, var_args = args[0], args[1:]

    if var_args and var_args[0] in ("-h", "--help"):
        conn = sqlite3.connect(DB_PATH)
        row = conn.execute("SELECT description FROM oneliners WHERE name = ?", (sname,)).fetchone()
        print(f"Usage: deck [@ssh-host] \"{sname}\" [args...]")
        print(row[0] if row and row[0] else "Run a saved Decky one-liner or recipe locally or via SSH.")
        return

    cmd = resolve_command(sname, var_args)
    if cmd is None:
        print(f"Error: '{sname}' not found in Decky one-liners or recipes.")
        sys.exit(1)

    if target:
        b64 = base64.b64encode((cmd + "\n").encode()).decode()
        # bash -c "$(...)" instead of "... | bash": the script is not read from stdin, so commands
        # that read stdin (read, cat, ssh without -n) can't swallow the rest of it.
        os.execvp("ssh", ["ssh", "-q", "-t", target, f'bash -c "$(echo {b64} | base64 -d)"'])
    else:
        os.execvp("bash", ["bash", "-c", cmd])


if __name__ == "__main__":
    main()
