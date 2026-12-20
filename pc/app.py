"""AirMic Windows desktop controls. Run with 64-bit Python 3.12."""
import ctypes as c
from ctypes import wintypes as win
import math
import os
from pathlib import Path
import shutil
import sys
import threading
import time
from tkinter import filedialog, messagebox

import customtkinter as ui
from PIL import Image

import deep_filter
import input_setup
import theme
import usb_mic
from audio import outputs, cable, device_snapshot, preferred_output
from echo import DEFAULT, Echo
from i18n import Labels, preference, save_preference
from qr_view import FullQr, _MonitorInfo, enlarge, expand_icon, qr_image
from receiver import Receiver, networks

VERSION = "Studio 0.4.3 · Experimental"
HOME = Path(__file__).parent
NONE = "No playback   /   stream only"
# Keep USB out of the list of real playback endpoints. It can never become
# an automatic choice, speaker monitor or echo-cancellation reference.
USB = "AirMic USB mic"

# CustomTkinter tracks AppsUseLightTheme through darkdetect on Windows.
# Tuples let it repaint the same widgets during a live session.
ui.set_appearance_mode("system")


def launch_geometry(work, frame, scale):
    """Use logical sizes for CTk and physical coordinates for window placement."""
    width = work.right - work.left
    height = work.bottom - work.top
    border = frame.bottom - frame.top
    if height - border >= round(682 * scale):
        return "888x682", False
    # A cascaded window can still put the last row behind the taskbar.
    x = work.left + max(0, (width - round(888 * scale) - (frame.right - frame.left)) // 2)
    y = work.top + max(0, (height - round(630 * scale) - border) // 2)
    return f"888x630+{x}+{y}", True


def startup_layout(window):
    # The taskbar and title bar are outside Tk's client area. A 1080p
    # display at 150% scaling can have only 640 logical pixels left.
    try:
        user = c.WinDLL("user32", winmode=0x800)
        locate = user.MonitorFromWindow
        locate.argtypes = [win.HWND, win.DWORD]
        locate.restype = win.HANDLE
        describe = user.GetMonitorInfoW
        describe.argtypes = [win.HANDLE, c.POINTER(_MonitorInfo)]
        info = _MonitorInfo(size=c.sizeof(_MonitorInfo))
        monitor = locate(window.winfo_id(), 2)  # MONITOR_DEFAULTTONEAREST
        if monitor and describe(monitor, c.byref(info)):
            scale = window._get_window_scaling()
            frame = win.RECT()
            # Fixed window with a caption, system menu and minimize button.
            if user.AdjustWindowRectExForDpi(c.byref(frame), 0x00CA0000, False, 0, round(96 * scale)):
                return launch_geometry(info.work, frame, scale)
    except (AttributeError, OSError):
        pass
    return "888x682", False


def menu(parent, choices, current, x, y, width, command):
    view = ui.CTkOptionMenu(parent, values=list(choices), width=width, height=36, corner_radius=8,
                            dynamic_resizing=False, command=command, fg_color=theme.FIELD, button_color=theme.FIELD,
                            button_hover_color=theme.HOVER, text_color=theme.TEXT,
                            dropdown_fg_color=theme.FIELD, dropdown_text_color=theme.TEXT,
                            dropdown_hover_color=theme.HOVER, font=("Segoe UI", 14))
    view.set(current)
    view.place(x=x, y=y)
    return view


class App(ui.CTk):
    def __init__(self, use_usb=False, nearby=True, low_latency=False):
        super().__init__()
        self.title(f"AirMic {VERSION}")
        self.t = Labels(preference())
        self.words = []
        geometry, compact = startup_layout(self)
        # A non-resizable Tk window can still restore to the system minimum
        # (just the caption). Give Windows the actual scaled client bounds.
        self._layout_size = geometry.partition("+")[0]
        width, height = map(int, self._layout_size.split("x"))
        self.minsize(width, height)
        self.maxsize(width, height)
        self.geometry(geometry)
        self.resizable(False, False)
        self.bind("<Map>", self._on_map, add="+")
        self.configure(fg_color=theme.BACKGROUND)
        self.iconbitmap(str(HOME / "AirMic.ico"))
        self.addresses = networks()
        self.engine = None
        self.allow_nearby = nearby
        self.low_latency = low_latency
        self.request = self.approval = None
        self.setup_thread = None
        self.setup_result = None
        self.usb = None
        self.usb_state = None
        self.usb_available = usb_mic.available()
        self.sharing = False
        self.invite = None
        self.full_qr = self.qr_source = None
        self.qr_session = None
        self.last_peak = 0
        self.current = NONE
        self.protocol("WM_DELETE_WINDOW", self.exit_app)

        # Reduce gaps only. Keep the same fonts, QR size and button targets.
        header = -12 if compact else 0
        top = 65 if compact else 87
        footer = 573 if compact else 625
        logo = ui.CTkImage(Image.open(HOME / "logo.png"), size=(42,42))
        ui.CTkLabel(self, text="", image=logo).place(x=26, y=22 + header)
        ui.CTkLabel(self, text="AirMic Studio", font=("Segoe UI", 19, "bold"),
                    text_color=theme.TEXT).place(x=80, y=20 + header)
        self.label(self, "receiver", 82, 51 + header, 10, theme.SUBTLE, True, width=128)
        self.language = menu(self, self.t.menu_entries(), self.t.current_entry(),
                             215, 25 + header, 190, self.change_language)
        self.status = self.label(self, "", 414, 31 + header, 14, theme.ACCENT, True, width=306)
        self.mute = self.button(self, "", 730, 25 + header, 132, self.toggle_mute)

        pair = ui.CTkFrame(self, width=342, height=501 if compact else 529, fg_color=theme.PANEL, corner_radius=19)
        pair.place(x=26, y=top)
        self.left = pair
        self.pair_title = self.label(pair, "", 24, 17, 21, theme.TEXT, True, width=294)
        self.tips = self.label(pair, "", 24, 51, 13, theme.SUBTLE, width=294, wraplength=294)
        self.picture = ui.CTkLabel(pair, text="", width=236, height=236, fg_color="white")
        self.picture.place(x=53, y=120)
        self.picture.configure(cursor="hand2")
        self.picture.bind("<Button-1>", self.toggle_full_qr)
        self.bind("<F11>", self.toggle_full_qr)
        self.bind("<Escape>", lambda event: self.close_full_qr())
        self.expand = ui.CTkButton(pair, text="F11", image=expand_icon(), compound="top",
                                   font=("Segoe UI", 11, "bold"), width=38, height=50,
                                   fg_color=theme.FIELD, hover_color=theme.HOVER,
                                   text_color=theme.TEXT, corner_radius=9, command=self.toggle_full_qr)
        self.pin = ui.CTkLabel(pair, text="", width=286, height=236, corner_radius=14,
                               fg_color=theme.FIELD, text_color=theme.TEXT,
                               font=("Consolas", 24, "bold"))
        offline = self.t("offline")
        share_y = 410 if compact else 432
        self.network = menu(pair, self.addresses or [offline], next(iter(self.addresses), offline),
                            23, 368 if compact else 378, 296, self.connect)
        self.share = self.button(pair, "", 23, share_y, 169, self.toggle_share, True)
        self.button(pair, "save", 200, share_y, 119, self.save_apk)
        self.hint = self.button(pair, "", 23, 452 if compact else 478, 296, self.toggle_discovery)

        route = ui.CTkFrame(self, width=477, height=229 if compact else 242, fg_color=theme.PANEL, corner_radius=19)
        route.place(x=385, y=top)
        self.label(route, "output", 23, 17, 20, theme.TEXT, True, width=344)
        self.db = self.label(route, "", 384, 23, 13, theme.ACCENT, True)
        self.db.configure(text="– dB")
        self.level = ui.CTkProgressBar(route, width=429, height=10, corner_radius=5,
                                       fg_color=theme.FIELD, progress_color=theme.ACCENT)
        self.level.set(0)
        self.level.place(x=24, y=60)
        # Studio starts as a local stream until the user selects an output.
        self.auto_select = False
        self.snapshot = device_snapshot()
        self.devices = {NONE: None}
        try:
            self.devices.update(outputs())
        except Exception as exc:
            messagebox.showwarning(self.t("playback_failed"), str(exc))
        self.current = USB if use_usb else NONE
        self.output = menu(route, self.output_names(), self.output_name(self.current),
                           23, 86, 331, self.choose_device)
        self.button(route, "refresh", 363, 86, 91, self.rescan_devices)
        self.explain = self.label(route, "", 24, 128, 13, theme.SUBTLE, width=430, wraplength=430)
        self.sound = self.button(route, "", 23, 185, 196, self.open_sound)
        self.copy = self.button(route, "copy", 230, 185, 224, self.copy_url)

        self.filters = ui.CTkFrame(self, width=477, height=263 if compact else 271, fg_color=theme.PANEL, corner_radius=19)
        self.filters.place(x=385, y=303 if compact else 345)
        self.label(self.filters, "filters", 23, 11, 20, theme.TEXT, True, width=430)
        self.switches = {}
        for attr, y in (("noise", 48), ("rumble", 86), ("echo", 126), ("gate", 169)):
            switch = ui.CTkSwitch(self.filters, text="", width=195, text_color=theme.TEXT,
                                  font=("Segoe UI", 14), progress_color=theme.ACCENT, fg_color=theme.SWITCH_OFF,
                                  button_color=theme.ON_ACCENT, button_hover_color=theme.SWITCH_HOVER,
                                  command=lambda key=attr: self.toggle_filter(key))
            # Set the speech defaults once. Rebinding the receiver reads
            # the current switches so a manual change survives reconnects.
            if attr in ("noise", "rumble"):
                switch.select()
            switch.place(x=23, y=y)
            self.words.append((switch, attr, 14, False))
            self.switches[attr] = switch
        backends = ["DeepFilterNet", "RNNoise"] if deep_filter.available() else ["RNNoise"]
        self.denoiser = backends[0]
        self.backend = menu(self.filters, backends, self.denoiser, 232, 42, 222, self.change_backend)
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
        link = ui.CTkFrame(self, width=342, height=48, fg_color=theme.PANEL, corner_radius=12)
        link.place(x=26, y=footer)
        ui.CTkFrame(link, width=1, height=28, fg_color=theme.FIELD).place(x=170, y=10)
        self.label(link, "link_rtt", 16, 4, 12, theme.SUBTLE, width=139)
        self.label(link, "link_loss", 187, 4, 12, theme.SUBTLE, width=139)
        self.rtt_value = self.label(link, "", 16, 22, 14, theme.ACCENT, True, width=139)
        self.loss_value = self.label(link, "", 187, 22, 14, theme.ACCENT, True, width=139)
        self.format_label = self.label(self, "", 390, footer + 2, 13, theme.TEXT, True, width=470)
        self.echo_status = self.label(self, "", 390, footer + 25, 12, theme.SUBTLE, width=470)
        self.apply_language(self.t.selection)
        self.after(200, self.start)

    def _on_map(self, event):
        if event.widget is self:
            self.after_idle(self._restore_layout)

    def _restore_layout(self):
        # Reapply logical dimensions after restore events settle. Omitting
        # startup coordinates keeps the user's chosen monitor and position.
        if self.state() == "normal":
            self.geometry(self._layout_size)

    def label(self, parent, key, x, y, size=14, color=theme.TEXT, bold=False, **kwargs):
        view = ui.CTkLabel(parent, text="", text_color=color, height=size+6, **kwargs)
        view.place(x=x, y=y)
        self.words.append((view, key, size, bold))
        return view

    def button(self, parent, key, x, y, width, command, primary=False, *, transient=False):
        view = ui.CTkButton(parent, text="", command=command, width=width, height=36, corner_radius=9,
                            text_color=theme.ON_ACCENT if primary else theme.TEXT, fg_color=theme.ACCENT if primary else theme.FIELD,
                            hover_color=theme.ACCENT_HOVER if primary else theme.HOVER)
        view.place(x=x, y=y)
        if not transient:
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
        self.update_link()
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
        if self.current == USB or (self.usb_available and not self.setup_thread and self.setup_result != "restart"):
            names.insert(1, self.t("usb"))
        return names

    def pair_labels(self):
        t = self.t
        self.pair_title.configure(text=t("install" if self.sharing else "pair"))
        self.tips.configure(text=t("install_help" if self.sharing else "pair_help"))
        self.share.configure(text=t("back" if self.sharing else "get"))
        self.hint.configure(state="disabled" if self.sharing else "normal")
        if self.request or self.invite:
            self.close_full_qr()
            self.expand.place_forget()
        elif self.qr_source is not None:
            self.expand.place(x=296, y=120)
        if self.request:
            self.pair_title.configure(text=t("pair_request"))
            self.tips.configure(text=t("pair_compare"))
            for button, key in [(self.allow, "pair_allow"), (self.decline, "pair_decline")]:
                button.configure(text=t(key), font=(t.font, 13, "bold"))
        elif self.invite:
            self.pair_title.configure(text=t("find_pc"))
            self.tips.configure(text=t("find_help"))
        elif not self.sharing:
            self.hint.configure(text=t("find_pc"))

    def start(self):
        if not self.addresses:
            messagebox.showerror("AirMic", self.t("no_network"))
            self.exit_app()
            return
        self.connect(next(iter(self.addresses)))
        if self.engine:
            self.refresh()
            self.after(2000, self.watch_devices)

    def input_action(self):
        if self.setup_thread:
            return "input_busy"
        if self.setup_result == "restart":
            return "sound"
        if self.current == NONE and self.usb_available:
            return "input_use"
        if (self.current == NONE or self.usb_state == "missing") and not self.usb_available:
            if usb_mic.HELPER.is_file() and input_setup.available():
                return "input_setup"
        return "sound"

    def open_sound(self):
        action = self.input_action()
        if action == "input_busy":
            return
        if action == "input_use":
            self.output.set(self.t("usb"))
            self.choose_device(self.t("usb"))
            return
        if action == "input_setup":
            if messagebox.askyesno("AirMic Studio", self.t("input_confirm"), default=messagebox.NO):
                if self.current == USB:
                    # --usb-mic may have selected an unavailable route. Clear
                    # it before any driver files appear, even during Refresh.
                    self.select_device(NONE)
                    self.output.set(self.t("none"))
                self.network.configure(state="disabled")
                self.setup_result = None
                self.setup_thread = threading.Thread(target=self.install_input, daemon=False)
                self.setup_thread.start()
                self.output_labels()
                self.after(250, self.finish_setup)
            return
        if self.usb and self.usb.state == "failed" and self.usb.error:
            messagebox.showwarning("AirMic", self.t("usb_failed") + "\n\n" + self.usb.error)
        else:
            os.startfile("ms-settings:sound")

    def install_input(self):
        # The vendor wizard can wait for UAC and user input. Keep all Tk
        # operations on the main thread while it runs.
        try:
            input_setup.install()
            self.setup_result = "restart"
        except input_setup.Cancelled:
            self.setup_result = "cancel"
        except Exception:
            self.setup_result = "failed"

    def finish_setup(self):
        if self.setup_thread.is_alive():
            self.after(250, self.finish_setup)
            return
        self.setup_thread = None
        self.network.configure(state="normal")
        self.output_labels()
        if self.setup_result == "restart":
            messagebox.showinfo("AirMic Studio", self.t("input_restart"))
        elif self.setup_result != "cancel":
            messagebox.showwarning("AirMic Studio", self.t("input_failed"))

    def refresh_networks(self):
        # Tethering often appears after Studio starts. Refresh choices without
        # rebinding TCP or replacing the current QR under an active caller.
        try:
            available = networks()
        except OSError:
            return
        if available != self.addresses:
            selected = self.network.get()
            self.addresses = available
            self.network.configure(values=list(available) or [self.t("offline")])
            self.network.set(selected if selected in available else self.t("offline"))

    def watch_devices(self):
        self.refresh_networks()
        if (self.engine and self.current not in (NONE, USB)
                and not self.engine.playback.active):
            self.select_device(NONE)
            self.output.set(self.t("none"))
            messagebox.showwarning("AirMic Studio", self.t("playback_failed"))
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
        self.refresh_networks()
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
        if self.setup_thread or name not in self.addresses:
            return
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
        if self.allow_nearby:
            self.engine.enable_nearby()
        self.change_backend(self.denoiser)
        for key in self.switches:
            self.toggle_filter(key)
        self.engine.controls.gain = self.gain.get()
        self.engine.controls.threshold = self.threshold.get()
        self.engine.set_muted(muted)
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

    def change_backend(self, value):
        self.denoiser = value
        if self.engine:
            self.engine.controls.deep_filter = value == "DeepFilterNet"

    def show_backend(self):
        controls = self.engine.controls
        label = self.denoiser
        if controls.noise and controls.deep_filter and self.engine.peer:
            if controls.deep_filter_error:
                label = "DeepFilterNet ! → RNNoise"
            elif not controls.deep_filter_ready:
                label = "DeepFilterNet… / RNNoise"
        if self.backend.get() != label:
            self.backend.set(label)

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

    def show_request(self, request):
        if self.approval:
            self.approval.destroy()
            self.approval = None
        self.request = request
        if request:
            # Keep each button bound to this exact TLS request. A delayed
            # event must never approve a different phone or a new PC session.
            nearby = self.engine.nearby
            panel = self.approval = ui.CTkFrame(self.left, width=306, height=246,
                                                fg_color=theme.PANEL, corner_radius=0)
            panel.place(x=18, y=115)
            ui.CTkLabel(panel, text=nearby.tag, font=("Consolas", 24, "bold"),
                        text_color=theme.TEXT).place(relx=.5, y=27, anchor="center")
            ui.CTkLabel(panel, text=request.code, font=("Consolas", 44, "bold"),
                        text_color=theme.ACCENT).place(relx=.5, y=82, anchor="center")
            self.timer = ui.CTkLabel(panel, text="", font=("Consolas", 16),
                                     text_color=theme.SUBTLE)
            self.timer.place(relx=.5, y=136, anchor="center")
            self.decline = self.button(panel, "", 5, 182, 140, lambda: nearby.decide(request, False),
                                       transient=True)
            self.allow = self.button(panel, "", 161, 182, 140, lambda: nearby.decide(request, True),
                                     primary=True, transient=True)
            self.allow.configure(state="disabled")
        self.pair_labels()

    def refresh_request(self, now):
        near = self.engine.nearby
        request = near.pending if near and not self.invite and not self.sharing else None
        if request is not self.request:
            self.show_request(request)
        if request:
            secs = max(0, math.ceil(request.deadline - now))
            self.timer.configure(text=f"{request.source}   ·   0:{secs:02}")
            if request.checked and secs and self.allow.cget("state") != "normal":
                self.allow.configure(state="normal")

    def close_full_qr(self):
        if self.full_qr is not None:
            self.full_qr.destroy()
            self.full_qr = None
            self.qr_session = None

    def qr_title(self, now):
        if not self.sharing:
            return self.t("pair")
        remaining = max(0, math.ceil(self.engine.apk_deadline - now))
        timer = self.t("transfer", time=f"{remaining//60}:{remaining%60:02}")
        return self.t("install") + "   ·   " + timer

    def toggle_full_qr(self, event=None):
        if self.full_qr is not None:
            self.close_full_qr()
            return
        if not self.engine or self.qr_source is None or self.request or self.invite:
            return
        now = time.monotonic()
        if self.sharing and now >= self.engine.apk_deadline:
            self.show_pair()
            return
        self.qr_session = self.engine.started if self.engine.peer else None
        self.full_qr = FullQr(self, self.qr_source, self.qr_title(now), self.t, self.close_full_qr)

    def check_qr_session(self):
        # A reconnect from the same IP is still a new session. Keep the
        # installer visible and leave the pairing view up on disconnect.
        if (self.full_qr is not None and not self.sharing and self.engine.peer
                and self.engine.started != self.qr_session):
            self.close_full_qr()

    def set_qr(self, text):
        self.close_full_qr()
        self.qr_source = qr_image(text)
        self.picture.configure(image=ui.CTkImage(enlarge(self.qr_source, 600), size=(236, 236)))
        self.picture.place(x=53, y=120)
        self.pair_labels()

    def show_pair(self):
        if self.request:
            self.show_request(None)
        self.sharing = False
        self.invite = None
        self.engine.cancel_discovery()
        self.pin.place_forget()
        self.engine.stop_sharing()
        self.set_qr(self.engine.pair)

    def toggle_discovery(self):
        if not self.engine or self.sharing:
            return
        if self.invite:
            self.show_pair()
            return
        self.invite = self.engine.discover()
        if self.invite:
            self.picture.place_forget()
            self.pin.configure(text=f"{self.invite.tag}\n\nPIN  {self.invite.pin}")
            self.pin.place(x=28, y=120)
            self.pair_labels()

    def toggle_share(self):
        if not self.engine:
            return
        if self.sharing:
            self.show_pair()
            return
        if self.invite:
            self.show_pair()
        try:
            url = self.engine.share_apk()
        except OSError as exc:
            messagebox.showerror(self.t("share_failed"), str(exc))
            return
        self.sharing = True
        self.set_qr(url)

    def save_apk(self):
        name = filedialog.asksaveasfilename(initialfile="AirMic-Studio.apk", defaultextension=".apk",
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
        if name == USB and (self.setup_thread or self.setup_result == "restart"):
            name = NONE
            self.output.set(self.t("none"))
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
                self.usb = usb_mic.UsbMic(self.engine, low_latency=self.low_latency)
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
        if self.setup_thread and name == NONE:
            self.sound.configure(text=self.t("input_busy"))
            self.explain.configure(text=self.t("usb_missing"))
            return
        if self.setup_result == "restart" and name in (NONE, USB):
            self.usb_state = self.usb.state if self.usb else None
            self.sound.configure(text=self.t("sound"))
            self.explain.configure(text=self.t("input_restart"))
            return
        if name == USB:
            self.usb_state = self.usb.state if self.usb else "starting"
            diagnostics = self.usb_state == "failed" and self.usb.error
            self.sound.configure(text=self.t("usb_details" if diagnostics else self.input_action()))
            key = "usb_" + self.usb_state
            if self.usb_state == "missing" and not usb_mic.HELPER.is_file():
                key = "route_stream"
            self.explain.configure(text=self.t(key))
            return
        self.sound.configure(text=self.t(self.input_action()))
        if name == NONE:
            # Only suggest USB on builds that actually include the helper.
            if self.usb_available:
                text = self.t("route_usb")
            elif any(cable(key) for key in self.devices):
                text = self.t("route_only")
            elif usb_mic.HELPER.is_file():
                text = self.t("usb_missing")
            else:
                text = self.t("route_stream")
        elif cable(name):
            mic = "CABLE Output" if "vb-audio" in name.lower() else ("DeckX Virtual Microphone" if "deckx" in name.lower() else "Line 1 (Virtual Audio Cable)")
            text = self.t("route_mic", mic=mic)
        else:
            text = self.t("route_monitor")
        self.explain.configure(text=text)

    def toggle_mute(self):
        if self.engine:
            self.engine.set_muted(not self.engine.controls.muted)
            self.mute_style(self.engine.controls.muted)

    def mute_style(self, muted):
        self.mute.configure(text=self.t("unmute" if muted else "mute"),
                            text_color=theme.ON_MUTE if muted else theme.TEXT,
                            fg_color=theme.MUTE_BUTTON if muted else theme.FIELD,
                            hover_color=theme.MUTE_HOVER if muted else theme.HOVER)

    def update_link(self):
        # The receiver collects observations on its network workers. Never
        # wait on a phone or send probes from the UI or the audio callback.
        e = self.engine
        delay = loss = "—"
        encoding = "48 kHz   /   —"
        if e and e.peer:
            channels, rtt, missing = e.stats.snapshot()
            if rtt is not None:
                delay = f"{rtt:.1f} {self.t('link_ms')}"
            if not e.using_opus:
                # The TLS stream does not expose TCP retransmissions.
                loss = f"—  ({self.t('link_tcp')})"
            elif missing is not None:
                loss = f"{missing:.1f}%"
            status = ("—" if channels is None else
                      self.t(("live_checking", "live_mono", "live_stereo")[channels]))
            bits = e.stream_bits
            codec = {None: "—", 16: "PCM16", 24: "PCM24", 32: "Float32"}[bits]
            stream = "Opus   /   UDP + AES" if e.using_opus else f"{codec}   /   TLS"
            encoding = f"48 kHz   /   {status}   /   {stream}"
        for label, value in ((self.rtt_value, delay), (self.loss_value, loss),
                             (self.format_label, encoding)):
            if label.cget("text") != value:
                label.configure(text=value)

    def refresh(self):
        e = self.engine
        # Remote commands update Controls under the audio lock. Only the Tk
        # thread touches widgets, and select/deselect do not invoke command.
        noise = self.switches["noise"]
        if bool(noise.get()) != e.controls.noise:
            (noise.select if e.controls.noise else noise.deselect)()
        self.show_backend()
        self.update_link()
        self.update_echo()
        now = time.monotonic()
        self.refresh_request(now)
        self.check_qr_session()
        if self.invite:
            if self.invite is not e.discovery or not self.invite.active():
                self.show_pair()
            else:
                secs = max(0, math.ceil(self.invite.deadline - now))
                self.hint.configure(text=f"{self.t('back')}   ·   {secs//60}:{secs%60:02}")
        if not self.sharing:
            action_state = "disabled" if e.peer else "normal"
            if self.hint.cget("state") != action_state:
                self.hint.configure(state=action_state)
        if self.sharing:
            secs = max(0, math.ceil(e.apk_deadline - now))
            self.hint.configure(text=self.t("transfer", time=f"{secs//60}:{secs%60:02}"))
            if secs == 0:
                self.show_pair()
            elif self.full_qr is not None:
                self.full_qr.set_title(self.qr_title(now))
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
        if self.setup_thread:
            messagebox.showinfo("AirMic Studio", self.t("input_busy"))
            return
        self.close_full_qr()
        self.stop_usb()
        if self.engine:
            self.stop_echo()
            self.engine.close()
        self.destroy()


if __name__ == "__main__":
    # A renamed executable must not attach an endpoint automatically.
    app = App(use_usb="--usb-mic" in sys.argv[1:], nearby="--no-nearby" not in sys.argv[1:],
              low_latency="--low-latency" in sys.argv[1:])
    try:
        app.mainloop()
    finally:
        app.stop_usb()
