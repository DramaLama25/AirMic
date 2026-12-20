"""10 ms blocks of interleaved little-endian Float32, left then right."""
import ctypes as c
import math
import os
import sys
import threading
import time
import winreg
from array import array
from pathlib import Path

from deep_filter import DeepFilter

# The packaged Windows receiver ships standard x64 PortAudio only. Ignore
# ASIO opt-ins from other applications in this process, leaving the OS alone.
if getattr(sys, "frozen", False):
    os.environ.pop("SD_ENABLE_ASIO", None)
import sounddevice as sd

RATE = 48000
SAMPLES = RATE // 100  # Frames per block, per channel.
CHANNELS = 2
SILENCE = bytes(SAMPLES * CHANNELS * 4)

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
    noise = False
    deep_filter = False
    deep_filter_ready = False
    deep_filter_error = ""
    rumble = False
    gate = False
    threshold = -45
    gain = 0
    muted = False
    echo = None


class _Channel:
    """Keep recursive filters and the RNNoise model independent on each side."""
    pole = math.exp(-2 * math.pi * 90 / RATE)

    def __init__(self):
        self.prev_x = self.prev_y = 0.0
        self.state = None

    def stop_noise(self):
        if self.state:
            rn.rnnoise_destroy(self.state)
            self.state = None

    def low_cut(self, samples):
        x, y = self.prev_x, self.prev_y
        for i, value in enumerate(samples):
            y = self.pole * (y + value - x)
            x = value
            samples[i] = y
        self.prev_x, self.prev_y = x, y

    def denoise(self, samples):
        if not self.state:
            self.state = rn.rnnoise_create(None)
            if not self.state:
                raise MemoryError("RNNoise could not start")
        # RNNoise expects floating point in PCM16 units. Scaling by a
        # power of two preserves the fractional bits on both sides.
        frame = (c.c_float * SAMPLES).from_buffer(samples)
        for i, value in enumerate(samples):
            samples[i] = value * 32768
        rn.rnnoise_process_frame(self.state, frame, frame)
        for i, value in enumerate(samples):
            samples[i] = value / 32768


class Filters:
    def __init__(self, controls):
        self.controls = controls
        self.controls.deep_filter_error = ""
        self.controls.deep_filter_ready = False
        self.worker = None
        self.channels = [_Channel() for _ in range(CHANNELS)]
        self.gate_gain = 0.0
        self.hold = 0

    def _stop_worker(self):
        self.controls.deep_filter_ready = False
        if self.worker is not None:
            self.worker.close()
            self.worker = None

    def _deep_filter(self, data):
        # Fall back to the existing RNNoise backend while loading the
        # optional model. Retry failures only after an explicit toggle.
        if self.controls.deep_filter_error:
            return None
        try:
            if self.worker is None:
                self.worker = DeepFilter()
            result = self.worker.process(data.tobytes())
            if result is None:
                return None
            enhanced = array("f", result)
            if len(enhanced) != len(data) or not all(map(math.isfinite, enhanced)):
                raise ValueError("Invalid DeepFilterNet audio.")
            self.controls.deep_filter_ready = True
            return enhanced
        except (OSError, RuntimeError, ValueError) as exc:
            self._stop_worker()
            self.controls.deep_filter_error = str(exc) or "DeepFilterNet unavailable."
            return None

    def reset(self):
        if self.worker is not None:
            self.worker.reset()
        for channel in self.channels:
            channel.stop_noise()
            channel.prev_x = channel.prev_y = 0.0
        self.gate_gain = 0.0
        self.hold = 0
        echo = self.controls.echo
        if echo is not None:
            echo.reset()

    def close(self):
        self._stop_worker()
        self.reset()

    def process(self, block, *, reset_silence=True):
        settings = self.controls
        if len(block) != len(SILENCE):
            raise ValueError("Expected 10 ms of stereo Float32 audio")

        rumble, noise = settings.rumble, settings.noise
        use_deep = noise and settings.deep_filter
        if not use_deep:
            self._stop_worker()
            settings.deep_filter_error = ""

        # Legacy streams use digital silence to signal mute. Framed PCM
        # carries a reset marker so quiet samples may safely round to zero.
        if settings.muted or (reset_silence and block == SILENCE):
            self.reset()
            return SILENCE

        # A non-finite value can poison a recursive filter indefinitely.
        # Drop the entire block before it reaches any native processors.
        data = array("f", block)
        if not all(-1.0 <= x <= 1.0 for x in data):
            if not all(map(math.isfinite, data)):
                self.reset()
                return SILENCE
            data = array("f", (max(-1.0, min(1.0, x)) for x in data))
            block = data.tobytes()

        # Estimate the room echo from unmodified audio, before denoising,
        # gating or gain. The off path leaves every sample untouched.
        echo = settings.echo
        if echo is not None:
            block = echo.process(block)
            data = array("f", block)

        for i, channel in enumerate(self.channels):
            if rumble:
                samples = data[i::CHANNELS]
                channel.low_cut(samples)
                data[i::CHANNELS] = samples
            else:
                channel.prev_x = channel.prev_y = 0.0
        enhanced = self._deep_filter(data) if use_deep else None
        for i, channel in enumerate(self.channels):
            if noise and enhanced is None:
                samples = data[i::CHANNELS]
                channel.denoise(samples)
                data[i::CHANNELS] = samples
            else:
                channel.stop_noise()
        if enhanced is not None:
            data = enhanced
        if rumble or noise:
            if not all(map(math.isfinite, data)):
                self.reset()
                return SILENCE

        # Open both channels from the louder side. A single gate envelope
        # keeps quiet details from jumping between speakers.
        if settings.gate:
            power = max(sum(x*x for x in data[i::CHANNELS]) / SAMPLES for i in range(CHANNELS))
            if power >= 10 ** (settings.threshold / 10):
                self.hold = 18
            if self.hold:
                self.gate_gain = 1.0
                self.hold -= 1
            else:
                self.gate_gain *= 0.83
                if self.gate_gain < 1e-5:
                    self.gate_gain = 0.0
        else:
            self.gate_gain = 1.0
            self.hold = 0

        scale = self.gate_gain * 10 ** (settings.gain / 20)
        if not scale:
            return SILENCE
        if not (noise or rumble) and scale == 1.0:
            return block
        peak = max(max(data), -min(data))
        if peak * scale > 1.0:
            scale = 1.0 / peak  # Limit both sides together to preserve balance.
        return array("f", (x * scale for x in data)).tobytes()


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
    """Only show Windows shared-mode playback endpoints with unique names."""
    # PortAudio caches devices at startup. The caller must close the single
    # playback stream before a rescan. The phone and local WAV stream use
    # separate sockets, so they stay connected throughout this operation.
    if rescan:
        if sd._initialized:
            sd._terminate()
        sd._initialize()
    result = {}
    seen = set()
    apis = sd.query_hostapis()
    for dev in sd.query_devices():
        if dev["max_output_channels"] and apis[dev["hostapi"]]["name"] == "Windows WASAPI":
            name = dev["name"]
            # A refresh can reorder PortAudio IDs. Neither the first nor
            # last matching device is a safe destination for live speech.
            if name in seen:
                result.pop(name, None)
            else:
                seen.add(name)
                result[name] = dev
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

    @property
    def active(self):
        try:
            return self.stream is not None and self.stream.active
        except (sd.PortAudioError, OSError):
            return False

    def select(self, device):
        old, self.stream = self.stream, None
        if old is not None:
            # An unplugged WASAPI stream can already be invalid. Still close
            # it and clear the route before attempting to open another one.
            for operation in (old.abort, old.close):
                try:
                    operation()
                except (sd.PortAudioError, OSError):
                    pass
        self.clear()
        if device is None:
            return

        # Shared WASAPI handles rate conversion at the selected endpoint.
        # Keep the internal queue at exactly 48 kHz in Float32.
        self.channels = min(device["max_output_channels"], 2)
        stream = sd.RawOutputStream(device=device["index"], samplerate=self.rate,
                                    channels=self.channels, dtype="float32", latency="low",
                                    extra_settings=sd.WasapiSettings(auto_convert=True),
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
            samples = memoryview(block).cast("f")
            self._level = max(max(samples), -min(samples))
            if not self.stream:
                return
            if self.channels == 1:
                block = array("f", ((l + r) * .5 for l, r in zip(samples[::2], samples[1::2]))).tobytes()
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
            reserve = int(self.rate * .03) * self.channels * 4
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
