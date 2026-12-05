# updater.py - GitHub update checker/installer and clean uninstaller

import glob
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from decky.db import get_setting

INSTALL_DIR = os.path.expanduser("~/.local/share/decky")
CONFIG_DIR = os.path.expanduser("~/.config/decky")
BIN_PATH = os.path.expanduser("~/.local/bin/decky")
APP_DESKTOP = os.path.expanduser("~/.local/share/applications/decky.desktop")
AUTOSTART_DESKTOP = os.path.expanduser("~/.config/autostart/decky.desktop")
ICON_PATH = os.path.expanduser("~/.local/share/icons/hicolor/scalable/apps/decky.svg")
BASHRC_D = os.path.expanduser("~/.bashrc.d")


def get_local_version():
    for path in (os.path.join(INSTALL_DIR, "VERSION"), os.path.join(os.path.dirname(os.path.dirname(__file__)), "VERSION")):
        if os.path.exists(path):
            return open(path).read().strip()
    return "1.0.0"


def check_remote_version(repo="jxllyroger/decky"):
    url = f"https://githubusercontent.com{repo}/main/VERSION"
    req = urllib.request.Request(url, headers={"User-Agent": "Decky-Updater"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return resp.read().decode().strip()


def apply_github_update(repo="jxllyroger/decky"):
    """Download main.zip from GitHub, update ~/.local/share/decky preserving config/DB, and restart."""
    zip_url = f"https://github.com/{repo}/archive/refs/heads/main.zip"
    tmp_dir = tempfile.mkdtemp(prefix="decky-update-")
    zip_path = os.path.join(tmp_dir, "main.zip")

    try:
        req = urllib.request.Request(zip_url, headers={"User-Agent": "Decky-Updater"})
        with urllib.request.urlopen(req, timeout=20) as resp, open(zip_path, "wb") as out:
            shutil.copyfileobj(resp, out)

        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(tmp_dir)

        extracted_dirs = [
            os.path.join(tmp_dir, d) for d in os.listdir(tmp_dir)
            if os.path.isdir(os.path.join(tmp_dir, d))
        ]
        if not extracted_dirs:
            raise RuntimeError("Downloaded archive was empty.")
        src_root = extracted_dirs[0]

        # Handle case where repo contains unpacked files OR a nested decky-release folder
        if not os.path.exists(os.path.join(src_root, "main.py")) and os.path.exists(os.path.join(src_root, "decky-release", "main.py")):
            src_root = os.path.join(src_root, "decky-release")

        if not os.path.exists(os.path.join(src_root, "main.py")):
            raise RuntimeError("Invalid Decky archive structure (main.py not found).")

        os.makedirs(INSTALL_DIR, exist_ok=True)
        for item in ("main.py", "VERSION", "README.md", "install.sh"):
            s = os.path.join(src_root, item)
            if os.path.exists(s):
                shutil.copy2(s, os.path.join(INSTALL_DIR, item))

        src_pkg = os.path.join(src_root, "decky")
        dst_pkg = os.path.join(INSTALL_DIR, "decky")
        if os.path.isdir(src_pkg):
            shutil.copytree(src_pkg, dst_pkg, dirs_exist_ok=True)

        svg_src = os.path.join(dst_pkg, "decky.svg")
        if os.path.exists(svg_src):
            os.makedirs(os.path.dirname(ICON_PATH), exist_ok=True)
            shutil.copy2(svg_src, ICON_PATH)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def restart_decky():
    main_py = os.path.join(INSTALL_DIR, "main.py")
    subprocess.Popen([sys.executable, main_py], start_new_session=True)
    os._exit(0)


def uninstall_decky(remove_config=False):
    """Remove all installed Decky files, desktop entries, and shell helpers."""
    jumper_name = (get_setting("jumper_name") or "decky").strip()

    for path in (BIN_PATH, APP_DESKTOP, AUTOSTART_DESKTOP, ICON_PATH,
                 os.path.join(BASHRC_D, "deck"), os.path.join(BASHRC_D, jumper_name)):
        if os.path.exists(path):
            os.remove(path)

    for sock in glob.glob(os.path.expanduser("~/.ssh/cm-*")):
        pass  # Leave active unrelated sockets untouched

    if os.path.exists(INSTALL_DIR):
        shutil.rmtree(INSTALL_DIR, ignore_errors=True)

    if remove_config and os.path.exists(CONFIG_DIR):
        shutil.rmtree(CONFIG_DIR, ignore_errors=True)
