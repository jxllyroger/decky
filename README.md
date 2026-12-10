# Decky

Linux native one-liner, recipe, and SSH automation tray app.

## Features
- **Floating Launcher (`Ctrl+K`):** Quick-search one-liners and multi-step recipes, filter by `@category` or `#recipe`, or run `>raw commands` directly into your active terminal window.
- **One-Liners & Recipes:** Organize reusable shell snippets with `{{VAR}}` template prompts, ordered multi-step execution, and optional smart bootstrap pre-scripts.
- **SSH Config Manager:** Non-destructive `~/.ssh/config` editor that preserves comments, `Include` directives, `Match` blocks, and automatic backups.
- **Multi-Jumper Wrapper Manager:** Define multiple custom SSH jump host shell functions in `~/.bashrc.d/` (each with its own target host, remote wrapper command, persistent `ControlPersist` socket, and tab completion for saved Decky commands).
- **CLI Companion (`deck`):** Run saved one-liners and recipes straight from the terminal or remotely through your configured Jumper functions.
- **Library Export/Import & GitHub Self-Updater:** Back up and restore one-liners, recipes, and jumpers as JSON, and pull updates directly from GitHub.

## Installation
```bash
./install.sh
```

## Jumper Usage
Open **Jumpers** from the system tray menu (or **Settings -> Manage Jumpers...**) to configure one or more SSH jump wrapper functions:

```bash
# Open an interactive shell on <target> via the configured jump host
<jumper_name> <target>

# Run a saved Decky one-liner or recipe on <target>
<jumper_name> <target> <oneliner_or_recipe> [var_args...]
```
