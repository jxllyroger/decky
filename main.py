#!/usr/bin/env python3
import fcntl
import os
import sys
from decky.tray import DeckyApp

if __name__ == "__main__":
    lock_dir = os.path.expanduser("~/.config/decky")
    os.makedirs(lock_dir, exist_ok=True)
    lock_file = open(os.path.join(lock_dir, "decky.lock"), "w")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Decky is already running.")
        sys.exit(0)

    app = DeckyApp()
    app.run()
