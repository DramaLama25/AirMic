"""Display a larger copy of the active QR without changing its lifetime."""
import ctypes as c
from ctypes import wintypes as win
import tkinter as tk

import customtkinter as ui
import qrcode
from PIL import Image, ImageDraw, ImageTk

import theme


def qr_image(text):
    # One pixel per module. Keep the four-module border in the source so
    # scaling never clips the quiet zone or places a control on top of it.
    code = qrcode.QRCode(border=4, box_size=1)
    code.add_data(text)
    code.make(fit=True)
    return code.make_image(fill_color="#0C121E", back_color="white").convert("RGB")


def enlarge(source, limit):
    """Integer module sizes keep edges sharp even on large high-DPI displays."""
    size = source.width * max(1, limit // source.width)
    return source.resize((size, size), Image.Resampling.NEAREST)


def expand_icon():
    def corners(color):
        im = Image.new("RGBA", (60, 60))
        pen = ImageDraw.Draw(im)
        for x, dx in ((6, 16), (53, -16)):
            for y, dy in ((6, 16), (53, -16)):
                pen.line([(x + dx, y), (x, y), (x, y + dy)], fill=color, width=6)
        return im

    return ui.CTkImage(light_image=corners(theme.TEXT[0]), dark_image=corners(theme.TEXT[1]),
                       size=(20, 20))


class _MonitorInfo(c.Structure):
    _fields_ = [("size", win.DWORD), ("monitor", win.RECT),
                ("work", win.RECT), ("flags", win.DWORD)]


def screen_geometry(owner):
    # Tk 8.6's native fullscreen mode puts the window on the primary
    # display even if Studio is on a different monitor. A pairing QR is
    # private, so keep it on the monitor containing the receiver.
    try:
        user = c.WinDLL("user32", winmode=0x800)
        locate = user.MonitorFromWindow
        locate.argtypes = [win.HWND, win.DWORD]
        locate.restype = win.HANDLE
        describe = user.GetMonitorInfoW
        describe.argtypes = [win.HANDLE, c.POINTER(_MonitorInfo)]
        describe.restype = win.BOOL
        info = _MonitorInfo(size=c.sizeof(_MonitorInfo))
        monitor = locate(owner.winfo_id(), 2)  # MONITOR_DEFAULTTONEAREST
        if monitor and describe(monitor, c.byref(info)):
            rect = info.monitor
            width, height = rect.right - rect.left, rect.bottom - rect.top
            return f"{width}x{height}+{rect.left}+{rect.top}"
    except (AttributeError, OSError):
        pass
    return (f"{owner.winfo_width()}x{owner.winfo_height()}"
            f"+{owner.winfo_rootx()}+{owner.winfo_rooty()}")


class FullQr(tk.Toplevel):
    def __init__(self, owner, source, title, labels, close):
        super().__init__(owner)
        self.withdraw()
        self.source = source
        self.side = None
        self.title("AirMic Studio")
        self.transient(owner)
        self.protocol("WM_DELETE_WINDOW", close)
        for key in ("<Escape>", "<F11>"):
            self.bind(key, lambda event: close())

        # Work in real Tk pixels. A second CTk scaling pass would blur the
        # module grid. The image itself stays white in either system theme.
        mode = int(ui.get_appearance_mode() == "Dark")
        background = theme.BACKGROUND[mode]
        foreground = theme.TEXT[mode]
        self.configure(background=background)
        self.heading = tk.Label(self, text=title, font=(labels.font, 16, "bold"),
                                bg=background, fg=foreground, pady=9)
        self.heading.pack(side="top", fill="x")
        self.done = tk.Button(self, text=labels("qr_close") + "   Esc", command=close,
                              cursor="hand2", font=(labels.font, 12, "bold"),
                              bg=theme.FIELD[mode], fg=foreground,
                              activebackground=theme.HOVER[mode], activeforeground=foreground,
                              relief="flat", padx=20, pady=6)
        self.done.pack(side="bottom", pady=12)
        self.code = tk.Label(self, bg=background, borderwidth=0, highlightthickness=0,
                             cursor="hand2", padx=0, pady=0)
        self.code.pack(expand=True, fill="both")
        self.code.bind("<Configure>", self.resize_code)
        self.code.bind("<Button-1>", lambda event: close())
        self.overrideredirect(True)
        self.geometry(screen_geometry(owner))
        self.deiconify()
        self.lift()
        self.done.focus_set()

    def resize_code(self, event):
        limit = min(event.width, event.height) - 16
        if limit < self.source.width or limit // self.source.width == self.side:
            return
        self.side = limit // self.source.width
        self.photo = ImageTk.PhotoImage(enlarge(self.source, limit), master=self)
        self.code.configure(image=self.photo)

    def set_title(self, text):
        if self.heading.cget("text") != text:
            self.heading.configure(text=text)
