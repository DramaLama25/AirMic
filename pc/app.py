"""AirMic Windows desktop controls. Run with 64-bit Python 3.12."""
import hashlib
import io
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from tkinter import filedialog, messagebox
import urllib.request
import zipfile

import customtkinter as ui
import qrcode
from PIL import Image

import theme
import usb_mic
from audio import outputs, cable, device_snapshot, preferred_output
from echo import DEFAULT, Echo
from i18n import Labels, preference, save_preference
from receiver import Receiver, networks

VERSION = "1.4-dev"
HOME = Path(__file__).parent
NONE = "No playback   /   stream only"
# Keep USB out of the list of real playback endpoints. It can never become
# an automatic choice, speaker monitor or echo-cancellation reference.
USB = "AirMic USB mic"
VAC_URL = "https://software.muzychenko.net/freeware/vac471lite.zip"
VAC_HASH = "1ed42a7e763bf6237438fb62191ae88b2922f014b37658b29d7801d72c9d5357"

# CustomTkinter tracks AppsUseLightTheme through darkdetect on Windows.
# Tuples let it repaint the same widgets during a live session.
ui.set_appearance_mode("system")


def menu(parent, choices, current, x, y, width, command):
    view = ui.CTkOptionMenu(parent, values=list(choices), width=width, height=36, corner_radius=8,
                            dynamic_resizing=False, command=command, fg_color=theme.FIELD, button_color=theme.FIELD,
                            button_hover_color=theme.HOVER, text_color=theme.TEXT,
                            dropdown_fg_color=theme.FIELD, dropdown_text_color=theme.TEXT,
                            dropdown_hover_color=theme.HOVER, font=("Segoe UI", 14))
    view.set(current)
    view.place(x=x, y=y)
    return view


def qr(text):
    # Keep a bright quiet border and sharp edges around every QR module.
    code = qrcode.QRCode(border=4, box_size=8)
    code.add_data(text)
    code.make(fit=True)
    im = code.make_image(fill_color="#0C121E", back_color="white").convert("RGB")
    return ui.CTkImage(im, size=(236, 236))


def driver(t):
    """VAC Lite stays separate. Never run code from a changed archive."""
    consent = messagebox.askokcancel(t("setup"), "\n\n".join(
        t(key) for key in ("license", "installer", "after_install")))
    if not consent:
        return
    try:
        folder = Path(sys.executable).parent if getattr(sys, "frozen", False) else HOME
        local = folder / "vac471lite.zip"
        if local.exists():
            data = local.read_bytes()
        else:
            with urllib.request.urlopen(VAC_URL, timeout=12) as response:
                data = response.read(16000000)
        if hashlib.sha256(data).hexdigest() != VAC_HASH:
            raise ValueError(t("mismatch"))
        dest = Path(tempfile.mkdtemp(prefix="AirMic-VAC-"))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(dest)
        os.startfile(str(dest / "setup.exe"), "runas", cwd=str(dest))
    except Exception as exc:
        messagebox.showerror(t("setup_failed"), str(exc))


class App(ui.CTk):
    def __init__(self, use_usb=False):
        super().__init__()
        self.title(f"AirMic {VERSION}")
        self.t = Labels(preference())
        self.words = []
        self.geometry("888x648")
        self.resizable(False, False)
        self.configure(fg_color=theme.BACKGROUND)
        self.iconbitmap(str(HOME / "AirMic.ico"))
        self.addresses = networks()
        self.engine = None
        self.usb = None
        self.usb_state = None
        self.usb_available = usb_mic.available()
        self.sharing = False
        self.last_peak = 0
        self.current = NONE
        self.deadline = 0
        self.protocol("WM_DELETE_WINDOW", self.exit_app)

        logo = ui.CTkImage(Image.open(HOME / "logo.png"), size=(42,42))
        ui.CTkLabel(self, text="", image=logo).place(x=26, y=22)
        ui.CTkLabel(self, text="AirMic", font=("Segoe UI", 27, "bold"),
                    text_color=theme.TEXT).place(x=80, y=20)
        self.label(self, "receiver", 82, 51, 10, theme.SUBTLE, True, width=128)
        self.language = menu(self, self.t.menu_entries(), self.t.current_entry(),
                             215, 25, 190, self.change_language)
        self.status = self.label(self, "", 414, 31, 14, theme.ACCENT, True, width=306)
        self.mute = self.button(self, "", 730, 25, 132, self.toggle_mute)

        pair = ui.CTkFrame(self, width=342, height=529, fg_color=theme.PANEL, corner_radius=19)
        pair.place(x=26, y=87)
        self.left = pair
        self.pair_title = self.label(pair, "", 24, 17, 21, theme.TEXT, True, width=294)
        self.tips = self.label(pair, "", 24, 51, 13, theme.SUBTLE, width=294, wraplength=294)
        self.picture = ui.CTkLabel(pair, text="", width=236, height=236, fg_color="white")
        self.picture.place(x=53, y=120)
        offline = self.t("offline")
        self.network = menu(pair, self.addresses or [offline], next(iter(self.addresses), offline),
                            23, 378, 296, self.connect)
        self.share = self.button(pair, "", 23, 432, 169, self.toggle_share, True)
        self.button(pair, "save", 200, 432, 119, self.save_apk)
        self.hint = self.label(pair, "", 24, 483, 13, theme.SUBTLE, width=294)

        route = ui.CTkFrame(self, width=477, height=242, fg_color=theme.PANEL, corner_radius=19)
        route.place(x=385, y=87)
        self.label(route, "output", 23, 17, 20, theme.TEXT, True, width=344)
        self.db = self.label(route, "", 384, 23, 13, theme.ACCENT, True)
        self.db.configure(text="– dB")
        self.level = ui.CTkProgressBar(route, width=429, height=10, corner_radius=5,
                                       fg_color=theme.FIELD, progress_color=theme.ACCENT)
        self.level.set(0)
        self.level.place(x=24, y=60)
        self.auto_select = not use_usb
        self.snapshot = device_snapshot()
        self.devices = {NONE: None}
        try:
            self.devices.update(outputs())
        except Exception as exc:
            messagebox.showwarning(self.t("playback_failed"), str(exc))
        self.current = USB if use_usb else preferred_output(self.devices, None, True) or NONE
        self.output = menu(route, self.output_names(), self.output_name(self.current),
                           23, 86, 331, self.choose_device)
        self.button(route, "refresh", 363, 86, 91, self.rescan_devices)
        self.explain = self.label(route, "", 24, 128, 13, theme.SUBTLE, width=430, wraplength=430)
        self.setup = self.button(route, "", 23, 185, 196, self.setup_mic)
        self.copy = self.button(route, "copy", 230, 185, 224, self.copy_url)

        self.filters = ui.CTkFrame(self, width=477, height=271, fg_color=theme.PANEL, corner_radius=19)
        self.filters.place(x=385, y=345)
        self.label(self.filters, "filters", 23, 11, 20, theme.TEXT, True, width=430)
        self.switches = {}
        for attr, y in (("noise", 48), ("rumble", 86), ("echo", 126), ("gate", 169)):
            switch = ui.CTkSwitch(self.filters, text="", width=195, text_color=theme.TEXT,
                                  font=("Segoe UI", 14), progress_color=theme.ACCENT, fg_color=theme.SWITCH_OFF,
                                  button_color=theme.ON_ACCENT, button_hover_color=theme.SWITCH_HOVER,
                                  command=lambda key=attr: self.toggle_filter(key))
            switch.place(x=23,y=y)
            self.words.append((switch, attr, 14, False))
            self.switches[attr] = switch
            if attr in ("noise", "rumble"):
                switch.select()
        self.label(self.filters, "noise_help", 240, 50, 13, theme.SUBTLE, width=214)
        self.label(self.filters, "rumble_help", 240, 88, 13, theme.SUBTLE, width=214)
        self.speakers = menu(self.filters, self.speaker_names(), self.t("default"), 232, 120, 222,
                             self.change_speaker)
        self.threshold = self.slider("threshold", -65, -20, -45, 237, 172, 143)
        self.gate_label = self.label(self.filters, "", 388, 171, 13, theme.SUBTLE)
        self.gate_label.configure(text="-45 dB")
        ui.CTkFrame(self.filters, height=1, width=429, fg_color=theme.FIELD).place(x=24, y=208)
        self.label(self.filters, "gain", 24, 226, 14, theme.TEXT, True, width=92)
        self.gain = self.slider("gain", -12, 18, 0, 123, 228, 257)
        self.gain_label = self.label(self.filters, "", 388, 226, 13, theme.ACCENT)
        self.gain_label.configure(text="0 dB")
        self.label(self, "format", 28, 620, 12, theme.SUBTLE, width=338)
        self.echo_status = self.label(self, "", 390, 620, 12, theme.SUBTLE, width=470)
        self.apply_language(self.t.selection)
        self.after(200, self.start)

    def label(self, parent, key, x, y, size=14, color=theme.TEXT, bold=False, **kwargs):
        view = ui.CTkLabel(parent, text="", text_color=color, height=size+6, **kwargs)
        view.place(x=x, y=y)
        self.words.append((view, key, size, bold))
        return view

    def button(self, parent, key, x, y, width, command, primary=False):
        view = ui.CTkButton(parent, text="", command=command, width=width, height=36, corner_radius=9,
                            text_color=theme.ON_ACCENT if primary else theme.TEXT, fg_color=theme.ACCENT if primary else theme.FIELD,
                            hover_color=theme.ACCENT_HOVER if primary else theme.HOVER)
        view.place(x=x, y=y)
        self.words.append((view, key, 13, True))
        return view

    def change_language(self, entry):
        selection = self.t.menu_entries()[entry]
        self.apply_language(selection)
        try:
            save_preference(selection)
        except OSError:
            messagebox.showwarning("AirMic", self.t("save_lang_failed"))

    def apply_language(self, selection):
        # Edit widgets in place. Never reopen sockets or audio streams, replace
        # the pairing QR or reset a download timer on a display-language change.
        using_default = self.speakers.get() == self.t("default")
        t = self.t = Labels(selection)
        self.language.configure(values=list(t.menu_entries()))
        self.language.set(t.current_entry())
        for view, key, size, bold in self.words:
            options = {"font": (t.font, size, "bold" if bold else "normal")}
            if isinstance(view, ui.CTkLabel):
                options.update(anchor="e" if t.rtl else "w", justify="right" if t.rtl else "left")
            if key:
                options["text"] = t(key)
            view.configure(**options)
        for menu_widget in (self.output, self.speakers, self.network, self.language):
            font = (t.font, 13 if menu_widget == self.speakers else 14)
            menu_widget.configure(font=font, dropdown_font=font, anchor="e" if t.rtl else "w")
        if not self.addresses:
            self.network.configure(values=[t("offline")])
            self.network.set(t("offline"))
        self.speakers.configure(values=self.speaker_names())
        if using_default:
            self.speakers.set(t("default"))
        self.output.configure(values=self.output_names())
        self.output.set(self.output_name(self.current))
        self.output_labels()
        self.pair_labels()
        self.mute_style(self.engine and self.engine.controls.muted)
        # The next regular UI tick refreshes the status and echo messages.
        if not self.engine:
            self.status.configure(text=t("waiting"))
            self.echo_status.configure(text=t("echo_off"))

    def output_name(self, name):
        if name == USB:
            return self.t("usb")
        return self.t("none") if name == NONE else name

    def output_names(self):
        names = [self.output_name(n) for n in self.devices]
        if self.usb_available or self.current == USB:
            names.insert(1, self.t("usb"))
        return names

    def pair_labels(self):
        t = self.t
        self.pair_title.configure(text=t("install" if self.sharing else "pair"))
        self.tips.configure(text=t("install_help" if self.sharing else "pair_help"))
        self.share.configure(text=t("back" if self.sharing else "get"))
        if not self.sharing:
            self.hint.configure(text=t("code_hint"))

    def start(self):
        if not self.addresses:
            messagebox.showerror("AirMic", self.t("no_network"))
            self.exit_app()
            return
        self.connect(next(iter(self.addresses)))
        if self.engine:
            self.refresh()
            self.after(2000, self.watch_devices)

    def setup_mic(self):
        if self.usb and self.usb.state == "failed" and self.usb.error:
            messagebox.showwarning("AirMic", self.t("usb_failed") + "\n\n" + self.usb.error)
        elif self.current == USB or any(cable(name) for name in self.devices):
            # The installer isn't needed a second time. Offer the Windows
            # sound panel so the user can check the recording device.
            os.startfile("ms-settings:sound")
        else:
            self.auto_select = True
            driver(self.t)

    def watch_devices(self):
        snapshot = device_snapshot()
        if snapshot is not None and snapshot != self.snapshot:
            self.snapshot = snapshot
            # Avoid interrupting an active call for unrelated device changes.
            # Refresh remains available if a different device is wanted.
            if self.current == NONE:
                self.rescan_devices()
        self.after(2000, self.watch_devices)

    def choose_device(self, name):
        # If someone explicitly picks stream-only, respect that preference
        # even when another device appears on the PC.
        self.auto_select = False
        choices = {self.t("none"): NONE, self.t("usb"): USB}
        self.select_device(choices.get(name, name))

    def rescan_devices(self):
        if not self.engine:
            return
        self.stop_echo()
        self.usb_available = usb_mic.available()
        old = self.current if self.current != NONE else None
        self.engine.playback.select(None)
        self.devices = {NONE: None}
        try:
            self.devices.update(outputs(rescan=True))
        except Exception as exc:
            messagebox.showwarning(self.t("refresh_failed"), str(exc))
        self.output.configure(values=self.output_names())
        self.speakers.configure(values=self.speaker_names())
        name = USB if old == USB else preferred_output(self.devices, old, self.auto_select) or NONE
        self.output.set(self.output_name(name))
        self.select_device(name)

    def connect(self, name):
        muted = bool(self.engine and self.engine.controls.muted)
        if self.engine:
            self.stop_usb()
            self.stop_echo()
            self.engine.close()
        try:
            self.engine = Receiver(*self.addresses[name])
        except OSError as exc:
            self.engine = None
            messagebox.showerror("AirMic", f"{self.t('listen_failed')}\n\n{exc}")
            self.exit_app()
            return
        for key in self.switches:
            self.toggle_filter(key)
        self.engine.controls.gain = self.gain.get()
        self.engine.controls.threshold = self.threshold.get()
        self.engine.controls.muted = muted
        self.mute_style(muted)
        self.select_device(self.current)
        self.show_pair()

    def slider(self, key, low, high, value, x, y, width):
        def changed(val):
            if self.engine:
                setattr(self.engine.controls, key, round(val))
            display = self.gain_label if key == "gain" else self.gate_label
            display.configure(text=f"{round(val)} dB")
        slider = ui.CTkSlider(self.filters, width=width, from_=low, to=high, number_of_steps=high-low,
                              command=changed, progress_color=theme.ACCENT, button_color=theme.TEXT, fg_color=theme.FIELD,
                              button_hover_color=theme.ACCENT)
        slider.set(value)
        slider.place(x=x, y=y)
        return slider

    def toggle_filter(self, key):
        enabled = bool(self.switches[key].get())
        if key == "echo":
            # Keep the picker available while off, including when the Windows
            # default is a virtual cable and cannot be used as a reference.
            if not enabled:
                self.stop_echo()
            return
        if self.engine:
            setattr(self.engine.controls, key, enabled)
        if key == "gate":
            self.threshold.configure(state="normal" if enabled else "disabled",
                                     progress_color=theme.ACCENT if enabled else theme.DISABLED)

    def speaker_names(self):
        return [self.t("default")] + [n for n in self.devices if n != NONE and not cable(n)]

    def change_speaker(self, name):
        # Reopen loopback with the new speaker on the next UI tick.
        self.stop_echo()

    def stop_echo(self):
        if self.engine and self.engine.controls.echo is not None:
            previous = self.engine.controls.echo
            self.engine.controls.echo = None
            previous.close()

    def update_echo(self):
        # Never capture playback just because the desktop app is open.
        e = self.engine
        color = theme.SUBTLE
        if not self.switches["echo"].get():
            status = self.t("echo_off")
        elif not e.peer or e.controls.muted:
            self.stop_echo()
            status = self.t("echo_ready" if not e.peer else "echo_paused")
        else:
            try:
                ref = e.controls.echo
                if ref is None:
                    ref = Echo()
                    speaker = self.speakers.get()
                    ref.start(DEFAULT if speaker == self.t("default") else speaker)
                    e.controls.echo = ref
                if ref.error or not ref.stream.is_active():
                    raise RuntimeError(ref.error)
                active = time.monotonic() - ref.last_sound < 1
                color = theme.ACCENT if active else theme.SUBTLE
                status = self.t("playback" if active else "waiting_audio") + "  /  " + ref.name[:36]
            except Exception:
                self.stop_echo()
                self.switches["echo"].deselect()
                self.toggle_filter("echo")
                messagebox.showwarning("AirMic", self.t("echo_failed"))
                status = self.t("echo_off")
        if self.echo_status.cget("text") != status:
            self.echo_status.configure(text=status, text_color=color)

    def show_pair(self):
        self.sharing = False
        self.engine.stop_sharing()
        self.pair_labels()
        self.picture.configure(image=qr(self.engine.pair))

    def toggle_share(self):
        if not self.engine:
            return
        if self.sharing:
            self.show_pair()
            return
        try:
            url = self.engine.share_apk()
        except OSError as exc:
            messagebox.showerror(self.t("share_failed"), str(exc))
            return
        self.sharing = True
        self.deadline = time.monotonic() + 300
        self.pair_labels()
        self.picture.configure(image=qr(url))

    def save_apk(self):
        name = filedialog.asksaveasfilename(initialfile="AirMic.apk", defaultextension=".apk",
                                             filetypes=[(self.t("apk"), "*.apk")])
        if name:
            try:
                shutil.copyfile(HOME / "AirMic.apk", name)
            except OSError as exc:
                messagebox.showerror(self.t("save_failed"), str(exc))

    def copy_url(self):
        if self.engine:
            self.clipboard_clear()
            self.clipboard_append(self.engine.stream_url())
            self.copy.configure(text=self.t("copied"))
            self.after(2300, lambda: self.copy.configure(text=self.t("copy")))

    def stop_usb(self):
        if self.usb:
            self.usb.close()
            self.usb = None
        self.usb_state = None

    def select_device(self, name):
        if not self.engine:
            self.current = name
            self.output_labels()
            return
        if name != USB:
            self.stop_usb()
        try:
            self.engine.playback.select(None if name == USB else self.devices[name])
            if name == USB and (not self.usb or self.usb.state in ("failed", "missing")):
                # Only a deliberate selection, Refresh or --usb-mic starts a
                # helper. Never redirect a failed microphone to the speakers.
                self.stop_usb()
                self.usb = usb_mic.UsbMic(self.engine)
        except Exception as exc:
            self.stop_usb()
            messagebox.showerror(self.t("playback_failed"), str(exc))
            name = NONE
            self.output.set(self.output_name(name))
        self.current = name
        if not self.usb_available:
            self.output.configure(values=self.output_names())
        self.output_labels()

    def output_labels(self):
        name = self.current
        if name == USB:
            self.usb_state = self.usb.state if self.usb else "starting"
            diagnostics = self.usb_state == "failed" and self.usb.error
            self.setup.configure(text=self.t("usb_details" if diagnostics else "sound"))
            self.explain.configure(text=self.t("usb_" + self.usb_state))
            return
        installed = any(cable(key) for key in self.devices)
        self.setup.configure(text=self.t("sound" if installed else "setup"))
        if name == NONE:
            text = self.t("route_only" if installed else "route_install")
        elif cable(name):
            mic = "CABLE Output" if "vb-audio" in name.lower() else ("DeckX Virtual Microphone" if "deckx" in name.lower() else "Line 1 (Virtual Audio Cable)")
            text = self.t("route_mic", mic=mic)
        else:
            text = self.t("route_monitor")
        self.explain.configure(text=text)

    def toggle_mute(self):
        if self.engine:
            ctl = self.engine.controls
            ctl.muted = not ctl.muted
            if self.usb and ctl.muted:
                self.usb.silence()
            self.engine.playback.clear()
            self.mute_style(ctl.muted)

    def mute_style(self, muted):
        self.mute.configure(text=self.t("unmute" if muted else "mute"),
                            text_color=theme.ON_MUTE if muted else theme.TEXT,
                            fg_color=theme.MUTE_BUTTON if muted else theme.FIELD,
                            hover_color=theme.MUTE_HOVER if muted else theme.HOVER)

    def refresh(self):
        e = self.engine
        self.update_echo()
        now = time.monotonic()
        if self.sharing:
            secs = max(0, math.ceil(self.deadline - now))
            self.hint.configure(text=self.t("transfer", time=f"{secs//60}:{secs%60:02}"))
            if secs == 0:
                self.show_pair()
        state = self.t("waiting")
        if self.usb and self.usb_state != self.usb.state:
            self.output_labels()
        usb_error = self.usb_state in ("missing", "failed")
        if self.usb_state == "starting":
            state = self.t("usb_starting")
        elif usb_error:
            state = self.t("usb_unavailable")
        elif e.peer:
            seconds = int(now - e.started)
            is_mic = self.current == USB or cable(self.current)
            route = "live" if is_mic else ("stream" if self.current == NONE else "monitor")
            state = f"{self.t(route)}  /  {e.peer}  /  {seconds//60:02}:{seconds%60:02}"
        if e.controls.muted:
            state = self.t("muted")
        self.status.configure(text=state, text_color=theme.MUTED if e.controls.muted or usb_error else theme.ACCENT)
        self.last_peak = max(e.playback.level, self.last_peak * .78)
        db = round(20 * math.log10(max(.0001, self.last_peak)))
        self.level.set(max(0, (db + 60) / 60))
        self.level.configure(progress_color=theme.CLIPPING if db >= -1 else theme.ACCENT)
        self.db.configure(text=f"{db} dB" if db > -60 else "– dB")
        self.after(65, self.refresh)

    def exit_app(self):
        self.stop_usb()
        if self.engine:
            self.stop_echo()
            self.engine.close()
        self.destroy()


if __name__ == "__main__":
    # The private USB test build is explicitly named for its default route.
    # Regular builds keep the user's existing cable-selection behavior.
    usb_build = (getattr(sys, "frozen", False)
                 and Path(sys.executable).stem.casefold() == "airmic-usb-test")
    app = App(use_usb=usb_build or "--usb-mic" in sys.argv[1:])
    try:
        app.mainloop()
    finally:
        app.stop_usb()
