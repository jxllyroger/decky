# ui/jumpers.py - Multi-Jumper manager modal

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from decky.db import get_jumpers, save_jumper, delete_jumper, NameExistsError
from decky.jumper import sync_jumpers, remove_jumper_file, validate_jumper_name


class JumpersWindow(Gtk.Window):
    def __init__(self):
        super().__init__(title="Jumpers")
        self.set_default_size(640, 400)
        self.set_border_width(10)
        self.set_position(Gtk.WindowPosition.CENTER)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add(vbox)

        self.store = Gtk.ListStore(str, str, str, str)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.connect("row-activated", lambda *_: self.on_edit(None))

        col_name = Gtk.TreeViewColumn("Function", Gtk.CellRendererText(), text=0)
        col_name.set_resizable(True)
        col_name.set_min_width(110)

        col_host = Gtk.TreeViewColumn("SSH Host", Gtk.CellRendererText(), text=1)
        col_host.set_resizable(True)
        col_host.set_min_width(120)

        col_cmd = Gtk.TreeViewColumn("Remote Cmd", Gtk.CellRendererText(), text=2)
        col_cmd.set_resizable(True)
        col_cmd.set_expand(True)

        col_en = Gtk.TreeViewColumn("Status", Gtk.CellRendererText(), text=3)
        col_en.set_min_width(80)

        self.tree.append_column(col_name)
        self.tree.append_column(col_host)
        self.tree.append_column(col_cmd)
        self.tree.append_column(col_en)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.add(self.tree)
        vbox.pack_start(scroll, True, True, 0)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        vbox.pack_start(btn_box, False, False, 0)

        btn_add = Gtk.Button(label="Add")
        btn_add.connect("clicked", self.on_add)
        btn_box.pack_start(btn_add, False, False, 0)

        btn_edit = Gtk.Button(label="Edit")
        btn_edit.connect("clicked", self.on_edit)
        btn_box.pack_start(btn_edit, False, False, 0)

        btn_delete = Gtk.Button(label="Delete")
        btn_delete.connect("clicked", self.on_delete)
        btn_box.pack_start(btn_delete, False, False, 0)

        self.refresh()

    def refresh(self):
        self.store.clear()
        for j in get_jumpers():
            self.store.append([
                j["name"],
                j["host"],
                j.get("remote_cmd", "ssh"),
                "Enabled" if j.get("enabled") else "Disabled",
            ])

    def get_selected_name(self):
        model, treeiter = self.tree.get_selection().get_selected()
        return model[treeiter][0] if treeiter else None

    def on_add(self, _):
        JumperDialog(self, None).run_and_save()
        self.refresh()

    def on_edit(self, _):
        name = self.get_selected_name()
        if not name:
            return
        jumpers = {j["name"]: j for j in get_jumpers()}
        JumperDialog(self, jumpers.get(name)).run_and_save()
        self.refresh()

    def on_delete(self, _):
        name = self.get_selected_name()
        if not name:
            return
        dialog = Gtk.MessageDialog(
            transient_for=self,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=f"Delete Jumper '{name}' and remove ~/.bashrc.d/{name}?"
        )
        if dialog.run() == Gtk.ResponseType.YES:
            try:
                delete_jumper(name)
                remove_jumper_file(name)
                self.refresh()
            except Exception as e:
                err = Gtk.MessageDialog(
                    transient_for=self, message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.OK, text=f"Failed to delete jumper:\n{e}"
                )
                err.run()
                err.destroy()
        dialog.destroy()


class JumperDialog:
    def __init__(self, parent, jumper):
        self.original_name = jumper["name"] if jumper else None
        self.dialog = Gtk.Dialog(
            title="Edit Jumper" if jumper else "Add Jumper",
            transient_for=parent,
            modal=True
        )
        self.dialog.set_default_size(480, 300)
        self.dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OK, Gtk.ResponseType.OK
        )

        grid = Gtk.Grid()
        grid.set_row_spacing(10)
        grid.set_column_spacing(10)
        grid.set_border_width(15)

        self.entry_name = self._row(grid, 0, "Function Name:", jumper["name"] if jumper else "")
        self.entry_host = self._row(grid, 1, "SSH Host:",      jumper["host"] if jumper else "khs")
        self.entry_time = self._row(grid, 2, "Cmd Timeout:",   jumper.get("timeout", "2h") if jumper else "2h")
        self.entry_rcmd = self._row(grid, 3, "Remote Cmd:",    jumper.get("remote_cmd", "ssh") if jumper else "ssh")

        self.chk_login_rc = Gtk.CheckButton(label="Load library into interactive logins")
        self.chk_login_rc.set_active(bool(jumper.get("login_rc", 1)) if jumper else True)
        grid.attach(Gtk.Label(label="Login Shell:", xalign=0), 0, 4, 1, 1)
        grid.attach(self.chk_login_rc, 1, 4, 1, 1)

        self.chk_enabled = Gtk.CheckButton(label="Enabled (write to ~/.bashrc.d/)")
        self.chk_enabled.set_active(bool(jumper.get("enabled", 1)) if jumper else True)
        grid.attach(Gtk.Label(label="Active:", xalign=0), 0, 5, 1, 1)
        grid.attach(self.chk_enabled, 1, 5, 1, 1)

        self.dialog.get_content_area().add(grid)
        self.dialog.show_all()

    def _row(self, grid, row, label, value):
        lbl = Gtk.Label(label=label, xalign=0)
        entry = Gtk.Entry()
        entry.set_hexpand(True)
        entry.set_text(value)
        grid.attach(lbl, 0, row, 1, 1)
        grid.attach(entry, 1, row, 1, 1)
        return entry

    def _error(self, msg):
        dlg = Gtk.MessageDialog(
            transient_for=self.dialog, message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK, text=msg
        )
        dlg.run()
        dlg.destroy()

    def run_and_save(self):
        while True:
            response = self.dialog.run()
            if response != Gtk.ResponseType.OK:
                break
            name = self.entry_name.get_text().strip()
            host = self.entry_host.get_text().strip()
            timeout = self.entry_time.get_text().strip() or "2h"
            rcmd = self.entry_rcmd.get_text().strip() or "ssh"
            login_rc = 1 if self.chk_login_rc.get_active() else 0
            enabled = 1 if self.chk_enabled.get_active() else 0

            if not (name and host):
                self._error("Function Name and SSH Host are required.")
                continue
            try:
                validate_jumper_name(name)
                save_jumper(name, host, timeout, rcmd, login_rc, enabled, self.original_name)
                sync_jumpers()
                break
            except NameExistsError:
                self._error(f"A jumper named '{name}' already exists.")
            except Exception as e:
                self._error(f"Failed to save jumper:\n{e}")
        self.dialog.destroy()
