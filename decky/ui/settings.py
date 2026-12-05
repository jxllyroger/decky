# ui/settings.py - Settings modal

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
import threading
import os
import shutil

from decky.db import get_setting, save_setting, get_oneliners
from decky.jumper import write_jumper, write_autostart
from decky.hotkey import normalize_hotkey, validate_hotkey
from decky.updater import get_local_version, check_remote_version, apply_github_update, restart_decky, uninstall_decky

KNOWN_TERMINALS = [
    "guake", "xterm", "gnome-terminal", "xfce4-terminal",
    "konsole", "tilix", "alacritty", "kitty", "terminator"
]

def detect_terminal():
    env_terminal = os.environ.get("TERMINAL")
    if env_terminal and shutil.which(env_terminal):
        return env_terminal
    for term in KNOWN_TERMINALS:
        if shutil.which(term):
            return term
    return ""

class SettingsWindow(Gtk.Window):
    def __init__(self):
        super().__init__(title="Settings")
        self.set_default_size(520, 650)
        self.set_border_width(15)
        self.set_position(Gtk.WindowPosition.CENTER)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        self.add(vbox)

        # --- App Section ---
        app_frame = Gtk.Frame(label="App")
        app_grid = Gtk.Grid()
        app_grid.set_row_spacing(10)
        app_grid.set_column_spacing(10)
        app_grid.set_border_width(10)
        app_frame.add(app_grid)
        vbox.pack_start(app_frame, False, False, 0)

        self.entry_hotkey   = self._row(app_grid, 0, "Hotkey:",   get_setting("hotkey")   or "<ctrl>+k")
        self.entry_terminal = self._row(app_grid, 1, "Terminal:", get_setting("terminal") or detect_terminal())

        lbl_autostart = Gtk.Label(label="Start on Login:", xalign=0)
        self.chk_autostart = Gtk.CheckButton()
        self.chk_autostart.set_active(get_setting("autostart") == "true")
        app_grid.attach(lbl_autostart,      0, 2, 1, 1)
        app_grid.attach(self.chk_autostart, 1, 2, 1, 1)

        hint = ("Restart Decky after changing the hotkey. Ctrl+K also deletes to end of line "
                "in terminals; <ctrl>+<alt>+k avoids that.")
        if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland":
            hint += ("\nWayland session detected: global hotkeys, window focus and auto-typing "
                     "may not work. An X11 session is more reliable.")
        lbl_hint = Gtk.Label(label=hint, xalign=0)
        lbl_hint.set_line_wrap(True)
        lbl_hint.set_max_width_chars(60)
        app_grid.attach(lbl_hint, 0, 3, 2, 1)

        # --- Jumper Section ---
        jmp_frame = Gtk.Frame(label="Jumper")
        jmp_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        jmp_outer.set_border_width(10)
        jmp_frame.add(jmp_outer)
        vbox.pack_start(jmp_frame, False, False, 0)

        toggle_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        toggle_box.pack_start(Gtk.Label(label="Enable Jumper:"), False, False, 0)
        self.chk_jumper = Gtk.CheckButton()
        self.chk_jumper.set_active(get_setting("jumper_enabled") == "true")
        self.chk_jumper.connect("toggled", self.on_jumper_toggled)
        toggle_box.pack_start(self.chk_jumper, False, False, 0)
        jmp_outer.pack_start(toggle_box, False, False, 0)

        self.jmp_grid = Gtk.Grid()
        self.jmp_grid.set_row_spacing(10)
        self.jmp_grid.set_column_spacing(10)
        jmp_outer.pack_start(self.jmp_grid, False, False, 0)

        self.entry_jmp_name    = self._row(self.jmp_grid, 0, "Function Name:", get_setting("jumper_name")       or "decky")
        self.entry_jmp_host    = self._row(self.jmp_grid, 1, "SSH Host:",      get_setting("jumper_host")       or "bastion")
        self.entry_jmp_timeout = self._row(self.jmp_grid, 2, "Cmd Timeout:",   get_setting("jumper_timeout")    or "2h")
        self.entry_jmp_rcmd    = self._row(self.jmp_grid, 3, "Remote Cmd:",    get_setting("jumper_remote_cmd") or "ssh")
        self.chk_login_rc = Gtk.CheckButton(label="Load library into interactive logins")
        self.chk_login_rc.set_active((get_setting("jumper_login_rc") or "true") == "true")
        self.jmp_grid.attach(Gtk.Label(label="Login Shell:", xalign=0), 0, 4, 1, 1)
        self.jmp_grid.attach(self.chk_login_rc, 1, 4, 1, 1)

        self.jmp_grid.set_sensitive(self.chk_jumper.get_active())
        self._uninstall_armed = False

        # --- Bootstrap Section ---
        boot_frame = Gtk.Frame(label="Bootstrap (Pre-script)")
        boot_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        boot_outer.set_border_width(10)
        boot_frame.add(boot_outer)
        vbox.pack_start(boot_frame, False, False, 0)

        boot_toggle_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        boot_toggle_box.pack_start(Gtk.Label(label="Enable Bootstrap:"), False, False, 0)
        self.chk_bootstrap = Gtk.CheckButton()
        self.chk_bootstrap.set_active(get_setting("bootstrap_enabled") == "true")
        self.chk_bootstrap.connect("toggled", self.on_bootstrap_toggled)
        boot_toggle_box.pack_start(self.chk_bootstrap, False, False, 0)
        boot_outer.pack_start(boot_toggle_box, False, False, 0)

        self.boot_grid = Gtk.Grid()
        self.boot_grid.set_row_spacing(8)
        self.boot_grid.set_column_spacing(10)
        boot_outer.pack_start(self.boot_grid, False, False, 0)

        self.boot_grid.attach(Gtk.Label(label="Pre-script:", xalign=0), 0, 0, 1, 1)
        self.combo_boot = Gtk.ComboBoxText()
        self.combo_boot.set_hexpand(True)
        saved_boot = get_setting("bootstrap_script") or ""
        names = [""] + [ol["name"] for ol in get_oneliners()]
        if saved_boot and saved_boot not in names:
            names.insert(1, saved_boot)
        active_idx = 0
        for idx, n in enumerate(names):
            self.combo_boot.append_text(n)
            if n == saved_boot:
                active_idx = idx
        self.combo_boot.set_active(active_idx)
        self.boot_grid.attach(self.combo_boot, 1, 0, 1, 1)

        self.boot_grid.attach(Gtk.Label(label="Smart Mode:", xalign=0), 0, 1, 1, 1)
        self.chk_boot_smart = Gtk.CheckButton(label="Only inject when command uses $ENV_VARS")
        self.chk_boot_smart.set_active((get_setting("bootstrap_smart") or "true") == "true")
        self.boot_grid.attach(self.chk_boot_smart, 1, 1, 1, 1)

        self.boot_grid.set_sensitive(self.chk_bootstrap.get_active())

        # --- Updates & Maintenance Section ---
        maint_frame = Gtk.Frame(label=f"Updates & Maintenance (v{get_local_version()})")
        maint_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        maint_outer.set_border_width(10)
        maint_frame.add(maint_outer)
        vbox.pack_start(maint_frame, False, False, 0)

        repo_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        repo_box.pack_start(Gtk.Label(label="GitHub Repo:"), False, False, 0)
        self.entry_repo = Gtk.Entry()
        self.entry_repo.set_text(get_setting("github_repo") or "jxllyroger/decky")
        self.entry_repo.set_hexpand(True)
        repo_box.pack_start(self.entry_repo, True, True, 0)
        maint_outer.pack_start(repo_box, False, False, 0)

        action_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.btn_update = Gtk.Button(label="Check for Updates")
        self.btn_update.connect("clicked", self.on_check_update)
        action_box.pack_start(self.btn_update, True, True, 0)

        self.btn_uninstall = Gtk.Button(label="Uninstall Decky")
        self.btn_uninstall.get_style_context().add_class("destructive-action")
        self.btn_uninstall.connect("clicked", self.on_uninstall)
        action_box.pack_start(self.btn_uninstall, True, True, 0)
        maint_outer.pack_start(action_box, False, False, 0)

        # Save button
        btn_save = Gtk.Button(label="Save")
        btn_save.connect("clicked", self.save)
        vbox.pack_start(btn_save, False, False, 0)

    def _row(self, grid, row, label, value):
        lbl = Gtk.Label(label=label, xalign=0)
        entry = Gtk.Entry()
        entry.set_hexpand(True)
        entry.set_text(value)
        grid.attach(lbl,   0, row, 1, 1)
        grid.attach(entry, 1, row, 1, 1)
        return entry

    def on_jumper_toggled(self, widget):
        self.jmp_grid.set_sensitive(widget.get_active())

    def on_bootstrap_toggled(self, widget):
        self.boot_grid.set_sensitive(widget.get_active())

    def save(self, _):
        hk_raw = self.entry_hotkey.get_text().strip()
        hk_err = validate_hotkey(hk_raw)
        if hk_err:
            self._show_error(hk_err)
            return
        new_hk = normalize_hotkey(hk_raw)
        hotkey_changed = new_hk != normalize_hotkey(get_setting("hotkey") or "<ctrl>+k")
        save_setting("hotkey", new_hk)
        save_setting("terminal",         self.entry_terminal.get_text().strip())
        autostart = self.chk_autostart.get_active()
        save_setting("autostart",        "true" if autostart else "false")
        write_autostart(autostart)

        save_setting("bootstrap_enabled", "true" if self.chk_bootstrap.get_active() else "false")
        save_setting("bootstrap_script",  self.combo_boot.get_active_text() or "")
        save_setting("bootstrap_smart",   "true" if self.chk_boot_smart.get_active() else "false")

        save_setting("jumper_enabled",   "true" if self.chk_jumper.get_active() else "false")
        save_setting("jumper_name",      self.entry_jmp_name.get_text().strip())
        save_setting("jumper_host",      self.entry_jmp_host.get_text().strip())
        save_setting("jumper_timeout",   self.entry_jmp_timeout.get_text().strip())
        save_setting("jumper_remote_cmd", self.entry_jmp_rcmd.get_text().strip())
        save_setting("jumper_login_rc", "true" if self.chk_login_rc.get_active() else "false")

        if self.chk_jumper.get_active():
            try:
                write_jumper()
            except Exception as e:
                err = Gtk.MessageDialog(transient_for=self, message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.OK, text=f"Failed to write jumper:\n{e}")
                err.run()
                err.destroy()
                return

        dialog = Gtk.MessageDialog(
            transient_for=self,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text="Settings saved."
        )
        dialog.run()
        dialog.destroy()
        self.destroy()
        if hotkey_changed:
            ask = Gtk.MessageDialog(
                message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.YES_NO,
                text="The new hotkey takes effect after a restart. Restart Decky now?")
            resp = ask.run()
            ask.destroy()
            if resp == Gtk.ResponseType.YES:
                restart_decky()

    def on_check_update(self, _):
        repo = self.entry_repo.get_text().strip() or "jxllyroger/decky"
        save_setting("github_repo", repo)
        self.btn_update.set_sensitive(False)
        self.btn_update.set_label("Checking GitHub...")

        def worker():
            try:
                remote_v = check_remote_version(repo)
                local_v = get_local_version()
                GLib.idle_add(self._on_version_checked, repo, local_v, remote_v, None)
            except Exception as exc:
                GLib.idle_add(self._on_version_checked, repo, None, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_version_checked(self, repo, local_v, remote_v, err):
        self.btn_update.set_sensitive(True)
        self.btn_update.set_label("Check for Updates")
        if err:
            self._show_error(f"Update check failed:\n{err}")
            return
        def _ver_tuple(v):
            try:
                return tuple(int(p) for p in v.lstrip("v").split("."))
            except Exception:
                return (0,)

        if _ver_tuple(remote_v) <= _ver_tuple(local_v):
            dlg = Gtk.MessageDialog(
                transient_for=self,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.OK,
                text=f"No updates available — you are up to date (v{local_v})."
            )
            dlg.run()
            dlg.destroy()
            return

        msg = f"Update available!\n\nInstalled: v{local_v}\nLatest on GitHub: v{remote_v}\n\nDownload and install now?"
        dlg = Gtk.MessageDialog(transient_for=self, message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.YES_NO, text=msg)
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.YES:
            self.btn_update.set_sensitive(False)
            self.btn_update.set_label("Updating...")
            def install_worker():
                try:
                    apply_github_update(repo)
                    GLib.idle_add(restart_decky)
                except Exception as exc:
                    GLib.idle_add(self._on_update_failed, str(exc))
            threading.Thread(target=install_worker, daemon=True).start()

    def _on_update_failed(self, err):
        self.btn_update.set_sensitive(True)
        self.btn_update.set_label("Check for Updates")
        self._show_error(f"Update failed:\n{err}")

    def on_uninstall(self, _):
        if not self._uninstall_armed:
            self._uninstall_armed = True
            self.btn_uninstall.set_label("Confirm Uninstall?")
            GLib.timeout_add(4000, self._reset_uninstall)
            return
        dlg = Gtk.MessageDialog(
            transient_for=self,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text="Also delete ~/.config/decky (your saved one-liners, recipes, and settings)?"
        )
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Keep Library", Gtk.ResponseType.NO, "Delete Everything", Gtk.ResponseType.YES)
        resp = dlg.run()
        dlg.destroy()
        if resp in (Gtk.ResponseType.YES, Gtk.ResponseType.NO):
            uninstall_decky(remove_config=(resp == Gtk.ResponseType.YES))
            os._exit(0)
        self._reset_uninstall()

    def _reset_uninstall(self):
        self._uninstall_armed = False
        self.btn_uninstall.set_label("Uninstall Decky")
        return False

    def _show_error(self, msg):
        dlg = Gtk.MessageDialog(
            transient_for=self,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=msg
        )
        dlg.run()
        dlg.destroy()
