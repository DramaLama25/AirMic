"""Studio's framed PCM transport, one 10 ms block at a time."""
from array import array

LOGIN = b"AirMic PCM v1   "
FRAMES = 480
MONO_FULL = 5  # Confirmed mono with a quiet, unequal stereo payload.
RESET = 0x80  # One-byte mute/route transition. No payload follows.


def layout(header):
    """High nibble is bytes per sample, low nibble is the channel hint."""
    width, channels = divmod(header & ~RESET, 16)
    if channels == MONO_FULL and not (header & RESET):
        channels = 2
    if width not in (2, 3, 4) or channels not in (0, 1, 2):
        raise ValueError("Invalid PCM frame header")
    if header & RESET:
        return width, channels, 0
    # While the phone checks its input it still sends both sides.
    return width, channels, FRAMES * width * (1 if channels == 1 else 2)


def decode(header, payload):
    """Decode little-endian PCM to Windows interleaved stereo Float32."""
    width, channels, size = layout(header)
    if len(payload) != size:
        raise ValueError("Incomplete PCM frame")
    if header & RESET:
        return bytes(FRAMES * 8)
    if width == 4:
        # Keep the Float32 path bit-exact. The normal filter chain handles
        # non-finite and out-of-range samples before any native processing.
        if channels != 1:
            return payload
        samples = array("f", payload)
    elif width == 2:
        samples = array("f", (v / 32768 for v in array("h", payload)))
    else:
        # Left-align packed PCM24 in signed 32-bit words. Its sign bit
        # becomes bit 31 and scaling by 2**-31 retains all 24 input bits.
        words = bytearray(size // 3 * 4)
        for offset in range(3):
            words[offset + 1::4] = payload[offset::3]
        samples = array("f", (v / 2147483648 for v in array("i", words)))
    if channels == 1:
        stereo = array("f", [0.0]) * (2 * FRAMES)
        stereo[::2] = stereo[1::2] = samples
        samples = stereo
    return samples.tobytes()
