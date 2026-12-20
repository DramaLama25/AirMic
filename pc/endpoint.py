"""Check Windows recording metadata without opening a stream or changing defaults."""
import ctypes as c
from functools import cache
import re

# WinMM metadata queries from mmddk.h. Both use a device index, no open handle.
_QUERY_ID = 0x0800 + 17
_QUERY_ID_SIZE = 0x0800 + 18


class _WaveInCaps(c.Structure):
    # WAVEINCAPSW from mmeapi.h. MAXPNAMELEN includes the terminating NUL.
    _fields_ = [
        ("wMid", c.c_uint16),
        ("wPid", c.c_uint16),
        ("vDriverVersion", c.c_uint32),
        ("szPname", c.c_wchar * 32),
        ("dwFormats", c.c_uint32),
        ("wChannels", c.c_uint16),
        ("wReserved1", c.c_uint16),
    ]


@cache
def _winmm():
    # Load the system DLL once. Each probe still requests a fresh device list.
    api = c.WinDLL("winmm.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    api.waveInGetNumDevs.argtypes = []
    api.waveInGetNumDevs.restype = c.c_uint
    api.waveInGetDevCapsW.argtypes = [c.c_size_t, c.POINTER(_WaveInCaps), c.c_uint]
    api.waveInGetDevCapsW.restype = c.c_uint
    api.waveInMessage.argtypes = [c.c_void_p, c.c_uint, c.c_void_p, c.c_size_t]
    api.waveInMessage.restype = c.c_uint
    return api


def _friendly_name(endpoint_id):
    import winreg

    # Windows 10/11 stores the full friendly name on this software device.
    # Use the opaque ID returned by WinMM, never enumerate detached devices.
    path = r"SYSTEM\CurrentControlSet\Enum\SWD\MMDEVAPI" + "\\" + endpoint_id
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        return winreg.QueryValueEx(key, "FriendlyName")[0]


def _full_name(api, index, short):
    size = c.c_size_t()
    width = c.sizeof(c.c_wchar)
    if api.waveInMessage(index, _QUERY_ID_SIZE, c.byref(size), 0):
        return ""
    if not width <= size.value <= 4096 or size.value % width:
        return ""
    key = c.create_unicode_buffer(size.value // width)
    if api.waveInMessage(index, _QUERY_ID, key, size.value):
        return ""
    if not key.value or "\\" in key.value:
        return ""
    try:
        full = _friendly_name(key.value)
    except OSError:
        return ""
    # A hot-plug can reassign the index between the capabilities and ID queries.
    return full if isinstance(full, str) and full.startswith(short) else ""


def _studio_name(name):
    # Windows localizes the line label and can number repeated USB installs.
    # Require the entire product name to avoid matching the older AirMic mic.
    name = name.strip().replace("（", "(").replace("）", ")")
    if name.endswith(")"):
        label, separator, name = name[:-1].rpartition("(")
        if not separator or not label.strip():
            return False
    return re.fullmatch(r"(?:[0-9]+- )?AirMic Studio", name, re.I) is not None


def studio_present() -> bool:
    """True for one unambiguous Studio input advertising stereo in WinMM.

    The USB helper can acknowledge attachment before Windows exposes the
    recording input. Enumeration cannot prove native precision or audio flow.
    """
    try:
        api = _winmm()
        found = False
        for index in range(api.waveInGetNumDevs()):
            caps = _WaveInCaps()
            if api.waveInGetDevCapsW(index, c.byref(caps), c.sizeof(caps)):
                continue  # An unrelated device may have disappeared mid-scan.
            name = caps.szPname
            # Long localized labels can put the product beyond WinMM's
            # 31 UTF-16 code units. A prefix alone is never confirmation.
            if len(name.encode("utf-16le", "surrogatepass")) == 62 and not name.endswith((")", "）")):
                name = _full_name(api, index, name)
            if _studio_name(name):
                if found or caps.wChannels != 2:
                    return False
                found = True
        return found
    except (AttributeError, OSError):
        return False
