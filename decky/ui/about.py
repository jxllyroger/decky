# ui/about.py - Startup splash banner and About dialog

import os
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GdkPixbuf, GLib

from decky.updater import get_local_version

ICON_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "decky.svg")


def _load_logo(size=56):
    if os.path.exists(ICON_PATH):
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(ICON_PATH, size, size, True)
        return Gtk.Image.new_from_pixbuf(pb)
    return Gtk.Image.new_from_icon_name("utilities-terminal", Gtk.IconSize.DIALOG)


def show_startup_splash(duration_ms=1600):
    """Display a brief centered splash banner when Decky launches."""
    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.set_default_size(310, 110)

    frame = Gtk.Frame()
    frame.set_shadow_type(Gtk.ShadowType.OUT)
    win.add(frame)

    hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
    hbox.set_border_width(18)
    frame.add(hbox)

    hbox.pack_start(_load_logo(52), False, False, 0)

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    vbox.set_valign(Gtk.Align.CENTER)
    hbox.pack_start(vbox, True, True, 0)

    lbl_title = Gtk.Label(xalign=0)
    lbl_title.set_markup(f"<span size='large' weight='bold'>Decky</span>  <span foreground='#22c55e' weight='bold'>v{get_local_version()}</span>")
    vbox.pack_start(lbl_title, False, False, 0)

    lbl_sub = Gtk.Label(label="Command & SSH Recipe Launcher", xalign=0)
    vbox.pack_start(lbl_sub, False, False, 0)

    win.show_all()
    GLib.timeout_add(duration_ms, lambda: (win.destroy(), False)[1])


class AboutDialog(Gtk.Dialog):
    def __init__(self, parent=None):
        super().__init__(title="About Decky", transient_for=parent, modal=True)
        self.set_default_size(360, 220)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.add_button("Close", Gtk.ResponseType.CLOSE)

        box = self.get_content_area()
        box.set_spacing(10)
        box.set_border_width(20)

        box.pack_start(_load_logo(64), False, False, 0)

        lbl_name = Gtk.Label()
        lbl_name.set_markup(f"<span size='x-large' weight='bold'>Decky</span>")
        box.pack_start(lbl_name, False, False, 0)

        lbl_ver = Gtk.Label()
        lbl_ver.set_markup(f"<span foreground='#22c55e' weight='bold'>Version {get_local_version()}</span>")
        box.pack_start(lbl_ver, False, False, 0)

        lbl_desc = Gtk.Label(label="Linux native one-liner, recipe, and SSH automation tray app.")
        lbl_desc.set_line_wrap(True)
        box.pack_start(lbl_desc, False, False, 0)

        lbl_repo = Gtk.Label()
        lbl_repo.set_markup("<small>" + "github." + "com/jxllyroger/decky" + "</small>")
        box.pack_start(lbl_repo, False, False, 0)

        self.show_all()
        self.run()
        self.destroy()
