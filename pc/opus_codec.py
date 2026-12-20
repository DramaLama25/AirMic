"""One raw Opus packet per 10 ms block of stereo Float32 audio on Windows."""
import ctypes as c
from functools import lru_cache
import math
from pathlib import Path
import threading

DLL = Path(__file__).resolve().with_name("opus.dll")
RATE = 48000
CHANNELS = 2
FRAMES = RATE // 100
MAX_PACKET = 500
BITRATE = 128000
_PCM = c.c_float * (FRAMES * CHANNELS)

# Public constants from libopus include/opus_defines.h.
_APPLICATION_AUDIO = 2049
_SET_BITRATE = 4002
_SET_VBR = 4006
_SET_COMPLEXITY = 4010
_SET_FORCE_CHANNELS = 4022
_RESET_STATE = 4028


@lru_cache(maxsize=1)
def _load(path):
    # Load only the DLL built alongside this module. PyInstaller extracts
    # both files in the same directory.
    lib = c.CDLL(str(path))
    lib.opus_get_version_string.argtypes = []
    lib.opus_get_version_string.restype = c.c_char_p
    if lib.opus_get_version_string() != b"libopus 1.6.1":
        raise OSError("Unexpected libopus version.")
    state, integer = c.c_void_p, c.c_int
    floats, error = c.POINTER(c.c_float), c.POINTER(integer)
    lib.opus_decoder_create.argtypes = [integer, integer, error]
    lib.opus_decoder_create.restype = state
    lib.opus_encoder_create.argtypes = [integer, integer, integer, error]
    lib.opus_encoder_create.restype = state
    lib.opus_packet_get_nb_samples.argtypes = [c.c_char_p, integer, integer]
    lib.opus_decode_float.argtypes = [state, c.c_char_p, integer, floats, integer, integer]
    lib.opus_encode_float.argtypes = [state, floats, integer, c.POINTER(c.c_ubyte), integer]
    # The ctl functions are variadic. Declare just their fixed arguments.
    lib.opus_decoder_ctl.argtypes = lib.opus_encoder_ctl.argtypes = [state, integer]
    lib.opus_decoder_destroy.argtypes = lib.opus_encoder_destroy.argtypes = [state]
    lib.opus_decoder_destroy.restype = lib.opus_encoder_destroy.restype = None
    return lib


def available():
    try:
        _load(DLL)
        return True
    except (OSError, AttributeError):
        return False


class _Codec:
    _state = None

    def __init__(self, encoder):
        self._lock = threading.Lock()
        try:
            self._lib = _load(DLL)
        except (OSError, AttributeError) as exc:
            raise OSError("The AirMic Opus library is unavailable.") from exc
        error = c.c_int()
        if encoder:
            self._destroy = self._lib.opus_encoder_destroy
            self._ctl = self._lib.opus_encoder_ctl
            self._state = self._lib.opus_encoder_create(RATE, CHANNELS, _APPLICATION_AUDIO, c.byref(error))
        else:
            self._destroy = self._lib.opus_decoder_destroy
            self._ctl = self._lib.opus_decoder_ctl
            self._state = self._lib.opus_decoder_create(RATE, CHANNELS, c.byref(error))
        if not self._state or error.value:
            self.close()
            raise OSError("Cannot start the Opus codec.")

    def _active(self):
        if not self._state:
            raise ValueError("The Opus codec is closed.")
        return self._state

    def reset(self):
        with self._lock:
            if self._ctl(self._active(), _RESET_STATE):
                raise OSError("Cannot reset the Opus codec.")

    def close(self):
        # ctypes releases the GIL during native calls. Keep the state alive
        # until any current encode, decode or reset finishes.
        with self._lock:
            if self._state:
                self._destroy(self._state)
                self._state = None

    def __del__(self):
        if self._state:
            self.close()


class Decoder(_Codec):
    """Use one decoder per stream. Reset on mute and stream discontinuities."""
    def __init__(self):
        super().__init__(False)

    def decode(self, data: bytes | None) -> bytes:
        # A null packet requests exactly one block of packet loss concealment.
        # Reject empty packets, which libopus also treats as packet loss.
        size = 0
        if data is not None:
            if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_PACKET:
                raise ValueError("Invalid Opus packet size.")
            size = len(data)
            if self._lib.opus_packet_get_nb_samples(data, size, RATE) != FRAMES:
                raise ValueError("Expected 10 ms of Opus audio.")
        pcm = _PCM()
        with self._lock:
            decoded = self._lib.opus_decode_float(self._active(), data, size, pcm, FRAMES, 0)
        if decoded != FRAMES or not all(map(math.isfinite, pcm)):
            raise ValueError("Invalid Opus packet.")
        return bytes(pcm)


class Encoder(_Codec):
    """Host-side reference sender for offline and loopback tests."""
    def __init__(self):
        super().__init__(True)
        for option, value in ((_SET_BITRATE, BITRATE), (_SET_VBR, 0), (_SET_COMPLEXITY, 6),
                              (_SET_FORCE_CHANNELS, CHANNELS)):
            if self._ctl(self._state, option, c.c_int(value)):
                self.close()
                raise OSError("Cannot configure the Opus encoder.")

    def encode(self, pcm: bytes) -> bytes:
        if not isinstance(pcm, bytes) or len(pcm) != c.sizeof(_PCM):
            raise ValueError("Expected 10 ms of stereo Float32 audio.")
        samples = _PCM.from_buffer_copy(pcm)
        if not all(-1.0 <= x <= 1.0 for x in samples):
            raise ValueError("Expected normalized, finite Float32 samples.")
        packet = (c.c_ubyte * MAX_PACKET)()
        with self._lock:
            size = self._lib.opus_encode_float(self._active(), samples, FRAMES, packet, MAX_PACKET)
        if size != BITRATE // 800:
            raise ValueError("Unexpected Opus encoder output.")
        return bytes(packet[:size])
