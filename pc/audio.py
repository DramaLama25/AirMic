"""AirMic audio engine. One block is exactly 10 ms of microphone sound."""
import audioop
import ctypes as c
import math
import os
import sys
import threading
import time
import winreg
from array import array
from pathlib import Path

# The packaged Windows receiver ships standard x64 PortAudio only. Ignore
# ASIO opt-ins from other applications in this process, leaving the OS alone.
if getattr(sys, "frozen", False):
    os.environ.pop("SD_ENABLE_ASIO", None)
import sounddevice as sd

RATE = 48000
SAMPLES = RATE // 100
SILENCE = bytes(SAMPLES * 2)

# Only the small native RNNoise library is needed. It works on the CPU and
# accepts 480 floating-point numbers in the same range as 16-bit audio.
rn = c.CDLL(str(Path(__file__).with_name("rnnoise.dll")))
rn.rnnoise_create.argtypes = [c.c_void_p]
rn.rnnoise_create.restype = c.c_void_p
rn.rnnoise_destroy.argtypes = [c.c_void_p]
rn.rnnoise_destroy.restype = None
rn.rnnoise_process_frame.argtypes = [c.c_void_p, c.POINTER(c.c_float), c.POINTER(c.c_float)]
rn.rnnoise_process_frame.restype = c.c_float
if rn.rnnoise_get_frame_size() != SAMPLES:
    raise RuntimeError("The installed RNNoise build needs a different frame size.")


class Controls:
    # Each control is a single value. The receiver reads these between blocks,
    # so toggling a filter never needs to restart the phone or the sound card.
    noise = True
    rumble = True
    gate = False
    threshold = -45
    gain = 0
    muted = False
    echo = None


class Filters:
    def __init__(self, controls):
        self.controls = controls
        self.prev_x = self.prev_y = 0.0
        self.gate_gain = 0.0
        self.hold = 0
        self.state = None
        self.pole = math.exp(-2 * math.pi * 90 / RATE)

    def close(self):
        if self.state:
            rn.rnnoise_destroy(self.state)
            self.state = None

    def reset(self):
        self.close()
        self.prev_x = self.prev_y = self.gate_gain = 0.0
        self.hold = 0

    def process(self, block):
        settings = self.controls
        if len(block) != len(SILENCE):
            raise ValueError("Expected 10 ms of PCM")

        # Estimate the room echo from unmodified audio, before denoising,
        # gating or gain. The off path leaves every sample untouched.
        echo = settings.echo
        if echo is not None and not settings.muted:
            block = echo.process(block)

        # A digital mute should immediately go silent, even if the filter
        # retained a little sound from the preceding syllable.
        if settings.muted or block == SILENCE:
            self.reset()
            return SILENCE

        samples = array("h", block)
        if settings.rumble:
            # One-pole high-pass filter. Remember the final sample so that
            # each new block continues smoothly from the preceding block.
            x, y = self.prev_x, self.prev_y
            data = []
            for value in samples:
                y = self.pole * (y + value - x)
                x = value
                data.append(y)
            self.prev_x, self.prev_y = x, y
        else:
            self.prev_x = self.prev_y = 0.0
            data = samples

        if settings.noise:
            if not self.state:
                self.state = rn.rnnoise_create(None)
                if not self.state:
                    raise MemoryError("RNNoise could not start")
            data = (c.c_float * SAMPLES)(*data)
            rn.rnnoise_process_frame(self.state, data, data)
        else:
            self.close()

        # Keep the gate open for 180 ms after speech, then fade out. This
        # protects the quiet ends of words and avoids abrupt clicks.
        if settings.gate:
            rms = math.sqrt(sum(x*x for x in data) / SAMPLES)
            if rms >= 32768 * 10 ** (settings.threshold / 20):
                self.hold = 18
            if self.hold:
                self.gate_gain = 1.0
                self.hold -= 1
            else:
                self.gate_gain *= 0.83
        else:
            self.gate_gain = 1.0
            self.hold = 0

        scale = self.gate_gain * 10 ** (settings.gain / 20)
        # Clamp before converting to signed 16-bit, so an over-loud sound
        # can't wrap around to the opposite end of the range.
        return array("h", (max(-32768, min(32767, round(x * scale))) for x in data)).tobytes()


def device_snapshot():
    """Read the active playback IDs without disturbing a running audio stream."""
    # Windows changes these IDs when installing a driver or plugging in a
    # device. This is a read-only check. We never set the system default.
    path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as devices:
            ids = set()
            for index in range(winreg.QueryInfoKey(devices)[0]):
                name = winreg.EnumKey(devices, index)
                with winreg.OpenKey(devices, name) as key:
                    if winreg.QueryValueEx(key, "DeviceState")[0] == 1:
                        ids.add(name)
            return ids
    except OSError:
        # A driver might be midway through creating or removing its entries.
        return None


def preferred_output(names, current, auto_select):
    """Preserve the user's choice. Only auto-select an actual virtual cable."""
    if current in names:
        return current
    if not current and auto_select:
        return next((name for name in names if cable(name)), None)
    return None


def outputs(rescan=False):
    """Only show Windows shared-mode playback endpoints, once each."""
    # PortAudio caches devices at startup. The caller must close the single
    # playback stream before a rescan. The phone and local WAV stream use
    # separate sockets, so they stay connected throughout this operation.
    if rescan:
        if sd._initialized:
            sd._terminate()
        sd._initialize()
    result = {}
    apis = sd.query_hostapis()
    for dev in sd.query_devices():
        if dev["max_output_channels"] and apis[dev["hostapi"]]["name"] == "Windows WASAPI":
            result[dev["name"]] = dev
    return result


def cable(name):
    # Never assume that the default speakers are a virtual cable.
    return any(s in name.lower() for s in ("virtual audio cable", "vb-audio virtual cable",
                                           "deckx audio cable", "vb-audio cable", "vac lite"))


class Playback:
    """Bridge the slightly different phone and PC clocks with a short queue."""
    MAX_BLOCKS = 12
    MAX_GAP = MAX_BLOCKS * SAMPLES / RATE

    def __init__(self):
        self.lock = threading.Lock()
        self.pending = bytearray()
        self.stream = None
        self.rate = RATE
        self.channels = 2
        self.clear()

    def _reset(self):
        # Called under the lock, including from the PortAudio callback.
        self.pending.clear()
        self.ready = False
        self.resampler = None
        self.last_data = None
        self._level = 0

    def clear(self):
        with self.lock:
            self._reset()

    def _expired(self, now):
        return self.last_data is not None and now - self.last_data > self.MAX_GAP

    @property
    def level(self):
        with self.lock:
            return 0 if self._expired(time.monotonic()) else self._level

    def select(self, device):
        if self.stream:
            self.stream.abort()
            self.stream.close()
            self.stream = None
        self.clear()
        if device is None:
            return

        self.rate = int(device["default_samplerate"])
        self.channels = min(device["max_output_channels"], 2)
        stream = sd.RawOutputStream(device=device["index"], samplerate=self.rate,
                                    channels=self.channels, dtype="int16", latency="low",
                                    callback=self.render)
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self.stream = stream

    def push(self, block):
        with self.lock:
            now = time.monotonic()
            # A partial startup reserve may otherwise survive a network stall
            # and play old speech when enough fresh blocks arrive.
            if self._expired(now):
                self._reset()
            self.last_data = now
            self._level = audioop.max(block, 2) / 32768
            if not self.stream:
                return
            if self.rate != RATE:
                block, self.resampler = audioop.ratecv(block, 2, 1, RATE, self.rate, self.resampler)
            if self.channels == 2:
                block = audioop.tostereo(block, 2, 1, 1)
            self.pending.extend(block)
            # A brief Wi-Fi interruption must not result in seconds of lag.
            if len(self.pending) > len(block) * self.MAX_BLOCKS:
                del self.pending[:-len(block) * 4]

    def render(self, out, frames, timing, status):
        size = len(out)
        with self.lock:
            if self._expired(time.monotonic()):
                self._reset()
            # Build 30 ms of reserve at startup or after a network hiccup.
            reserve = int(self.rate * .03) * self.channels * 2
            if not self.ready and len(self.pending) >= max(reserve, size):
                self.ready = True
            if self.ready:
                n = min(size, len(self.pending))
                out[:n] = bytes(self.pending[:n])
                del self.pending[:n]
                self.ready = n == size
            else:
                n = 0
            if n < size:
                out[n:] = bytes(size - n)
