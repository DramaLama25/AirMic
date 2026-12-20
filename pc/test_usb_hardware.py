r"""Manual Windows integration test. Run only on a PC prepared for USB/IP.

    python pc/test_usb_hardware.py C:\path\to\airmic-usb.exe [--exclusive] [--measure-delay] [--low-latency]
    python pc/test_usb_hardware.py --live-cadence 40

For --live-cadence, leave Studio open with the USB mic active. Minimize and
restore the receiver during the test. Only callback frame counts and timing
are measured. No samples are retained, played or analyzed. A muted stream
also has a clock, so passing this check alone cannot prove audible speech.

The helper mode requires the receiver's dependencies and rnnoise.dll beside audio.py.
Close other AirMic sessions first. The helper temporarily attaches a USB mic.
Only synthetic tones travel over loopback. Nothing is played or saved. The test
never requests the default input and never changes Windows privacy or volume.
Windows can change its default input on device arrival. The two shared clients
check channel separation and signals below one PCM16 step. Add --exclusive to
also require a native 48 kHz stereo PCM32 stream and exact sample bytes.
Use --measure-delay for local TLS send to WASAPI callback timings. This
excludes Android recording, Wi-Fi and the downstream calling application.
"""
import argparse
from array import array
from collections import deque
from contextlib import contextmanager, ExitStack
import hashlib
import hmac
import ipaddress
import math
from pathlib import Path
import queue
import re
import socket
import ssl
from statistics import median
import subprocess
import sys
import threading
import time

from endpoint import studio_present
from usb_mic import SILENCE, ready_port

RATE = 48000


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def endpoints(sd):
    # PortAudio caches its device list. Only rescan before opening a stream or
    # after BOTH clients have closed. Never reuse an index across rescans.
    if sd._initialized:
        sd._terminate()
    sd._initialize()
    apis = sd.query_hostapis()
    require(any(a["name"] == "Windows WASAPI" for a in apis), "WASAPI is unavailable")
    return [d for d in sd.query_devices()
            if apis[d["hostapi"]]["name"] == "Windows WASAPI"
            and "airmic" in d["name"].casefold()]


def wait_for_device(sd, present, timeout):
    deadline = time.perf_counter() + timeout
    while True:
        matches = endpoints(sd)
        if not present and not matches and not studio_present():
            print("Detached: no AirMic WASAPI endpoint remains.", flush=True)
            return
        if present and matches:
            require(len(matches) == 1, "Ambiguous AirMic endpoints. Refusing capture.")
            device = matches[0]
            inputs = device["max_input_channels"]
            outputs = device["max_output_channels"]
            print(f"AirMic WASAPI #{device['index']}: {inputs} in, {outputs} out, "
                  f"default {device['default_samplerate']:g} Hz", flush=True)
            require(re.search(r"(?:^|\()(?:\d+- )?AirMic Studio\)?$", device["name"], re.I),
                    "Refusing an input other than AirMic Studio")
            # A two-channel maximum alone can't prove independent channels.
            require(inputs >= 2 and outputs == 0, "Expected stereo capture with no playback")
            if studio_present():
                return device
        if time.perf_counter() >= deadline:
            raise RuntimeError("AirMic input did not appear" if present else
                               "AirMic still enumerates after helper exit. Check USB/IP attachment.")
        time.sleep(.5)


def live_cadence(sd, seconds):
    """Compare shared WASAPI delivery with the PC clock on an existing Studio input."""
    device = wait_for_device(sd, True, 0)
    index = device["index"]
    require(isinstance(index, int) and index >= 0, "Refusing an implicit input device")
    rate = device["default_samplerate"]
    require(math.isfinite(rate) and rate > 0, "Invalid WASAPI sample rate")
    frames = warnings = 0

    def count(_data, size, _timing, status):
        nonlocal frames, warnings
        frames += size
        if status:
            warnings += 1

    # Keep audio out of the measurement. Client.collect copies sample data
    # for the synthetic tone checks, which is unnecessary with a live phone.
    with sd.RawInputStream(device=index, samplerate=rate, channels=2, dtype="float32",
                           blocksize=0, latency="high", callback=count) as stream:
        time.sleep(.5)
        require(frames > 0, "No WASAPI callbacks during warmup")
        print("Counting frames. Minimize and restore Studio during the test.", flush=True)
        start, first, initial_warnings = time.perf_counter(), frames, warnings
        previous, before = start, first
        worst = 1.0
        for i in range(1, seconds + 1):
            time.sleep(1)
            now, current, flags = time.perf_counter(), frames, warnings
            require(stream.active, f"WASAPI capture stopped in interval {i}")
            elapsed = now - start
            audio = (current - first) / rate
            ratio = (current - before) / (rate * (now - previous))
            if abs(ratio - 1) > abs(worst - 1):
                worst = ratio
            print(f"{i:3d}  {audio:.3f} s delivered / {elapsed:.3f} s elapsed  "
                  f"interval {ratio:.1%}  overall {audio / elapsed:.1%}", flush=True)
            previous, before = now, current

    # Shared audio arrives in bursts. Allow scheduling jitter at boundaries,
    # but catch a slow minimized period even in a long otherwise healthy run.
    require(flags == initial_warnings, f"{flags - initial_warnings} WASAPI callback warnings")
    require(.90 <= worst <= 1.10 and .98 <= audio / elapsed <= 1.02,
            f"WASAPI delivered {audio / elapsed:.1%} of real time (expected 98-102%). "
            f"Worst interval {worst:.1%} (expected 90-110%).")
    print(f"PASS: {current - first} stereo frames at {rate:g} Hz over {elapsed:.3f} s.")


@contextmanager
def attach(exe, timeout, low_latency=False):
    # Inherit stderr for the helper's driver diagnostics. An asynchronous read
    # lets us bound startup even if the driver never completes the attachment.
    ready = queue.Queue()
    args = [str(exe)] + (["--low-latency"] if low_latency else [])
    child = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             bufsize=0, creationflags=subprocess.CREATE_NO_WINDOW)

    def read_status():
        ready.put(ready_port(child.stdout.readline(64)))

    # Keep a stuck native pipe write from stranding the test in the driver.
    # The main thread can still close stdin and wait for normal detachment.
    pending = queue.Queue(maxsize=10)
    failures = queue.SimpleQueue()

    def feed():
        try:
            while (block := pending.get()) is not None:
                require(child.stdin.write(block) == len(block), "Incomplete helper pipe write")
        except Exception as error:
            failures.put(error)

    def send(block, reset=False):
        if not failures.empty():
            raise failures.get()
        try:
            pending.put((b"R" if reset else b"F") + block, timeout=2)
        except queue.Full:
            raise RuntimeError("Helper stopped consuming PCM") from None

    writer = threading.Thread(target=feed, daemon=True)
    try:
        threading.Thread(target=read_status, daemon=True).start()
        try:
            port = ready.get(timeout=timeout)
        except queue.Empty:
            raise RuntimeError("Timed out waiting for helper READY") from None
        require(port is not None, "Expected READY from an AirMic Studio Float32 helper")
        print(f"Attached on port {port}", flush=True)
        writer.start()
        yield send
    finally:
        # Close only our pipe. The helper owns its attachment and detaches on
        # EOF. Never issue a global USB/IP detach or terminate another process.
        if writer.is_alive():
            try:
                pending.put(None, timeout=.5)
            except queue.Full:
                pass
            writer.join(timeout=1)
        try:
            child.stdin.close()
        except BrokenPipeError:
            pass
        try:
            status = child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise RuntimeError("Helper hung on EOF. Check its USB/IP attachment.") from None
        finally:
            child.stdout.close()
        if not failures.empty() and sys.exc_info()[0] is None:
            raise failures.get()
        if status and sys.exc_info()[0] is None:
            raise RuntimeError(f"Helper exited with status {status}")


@contextmanager
def phone(receiver):
    prefix, address, port, pin = receiver.pair.split("|")[:4]
    require(prefix == "AirMic2", "Expected an AirMic Studio receiver")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # Authenticate the exact session certificate below.
    with socket.create_connection((address, int(port)), timeout=3) as raw:
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with context.wrap_socket(raw) as tls:
            actual = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
            require(hmac.compare_digest(actual, pin), "Unexpected receiver certificate")
            from receiver import read_exact
            import pcm_stream
            tls.sendall(receiver.token.encode("ascii") + b"X" + pcm_stream.LOGIN)
            require(tls.recv(1) == b"X", "Receiver rejected the framed synthetic phone")
            read_exact(tls, 16)

            class SyntheticPhone:
                @staticmethod
                def sendall(block):
                    tls.sendall(b"\x42" + block)  # Float32 stereo

                @staticmethod
                def resume():
                    # Wake a reader still waiting for the first post-mute
                    # packet. Reply only after the old stream is drained.
                    tls.sendall(b"\xc2")
                    marker = read_exact(tls, 5)
                    require(marker[:1] == pcm_stream.RESUME, "Missing PCM resume request")
                    tls.sendall(marker)

            yield SyntheticPhone()


def tone(frequencies, amplitude):
    """Both tones complete an integer number of cycles in one 10 ms block."""
    return array("f", (amplitude * math.sin(2 * math.pi * hz * i / RATE)
                       for i in range(RATE // 100) for hz in frequencies)).tobytes()


def tone_fraction(values, hz):
    # Independent 20 ms windows tolerate occasional USB packet timing jumps.
    size = RATE // 50
    angles = [2 * math.pi * hz * i / RATE for i in range(size)]
    cosine = [math.cos(a) for a in angles]
    sine = [math.sin(a) for a in angles]
    energy = 0
    for start in range(0, len(values) - size + 1, size):
        window = values[start:start + size]
        energy += math.sumprod(window, cosine) ** 2 + math.sumprod(window, sine) ** 2
    return 2 * energy / max(1e-30, size * math.sumprod(values, values))


def check_stereo(raw, frequencies, reference, exclusive, label):
    require(len(raw) % 8 == 0 and len(raw) >= RATE * 8 * .4,
            f"{label}: too few or incomplete stereo frames")
    samples = ([v / 2**31 for v in array("i", raw)] if exclusive else array("f", raw))
    require(all(map(math.isfinite, samples)), f"{label}: invalid Float32 samples")
    if not frequencies:
        peak = max(map(abs, samples))
        print(f"{label}: silence peak {peak:.9f}", flush=True)
        require(peak <= (0 if exclusive else 2 ** -22), f"{label}: unexpected sound")
        return
    for i, hz in enumerate(frequencies):
        values = samples[i::2]
        rms = math.sqrt(math.sumprod(values, values) / len(values))
        wanted = tone_fraction(values, hz)
        other = tone_fraction(values, frequencies[1 - i])
        print(f"{label} {'LR'[i]}: RMS {rms:.9f}, {hz} Hz {wanted:.1%}, bleed {other:.2%}",
              flush=True)
        require(0 < rms < .8 and wanted > .70 and other < .01,
                f"{label}: missing, distorted or mixed {hz} Hz tone")
    # Shared audio can be scaled by the system mixer. With exclusive native
    # access we also expect a complete processed 10 ms block, byte-for-byte.
    if exclusive:
        pcm = array("i", (math.trunc(v * 2**31 + math.copysign(.5, v))
                          for v in array("f", reference)))
        require(pcm.tobytes() in raw, f"{label}: PCM32 sample bits changed in exclusive mode")


class Client:
    """Keep only a short in-memory window of this explicitly selected input."""

    def __init__(self, sd, device, stack, number, exclusive=False):
        index = device["index"]
        require(isinstance(index, int) and index >= 0, "Refusing an implicit input device")
        self.name = f"{'exclusive' if exclusive else 'shared'} client {number}"
        self.exclusive = exclusive
        self.frames = deque(maxlen=1024)
        self.timed = None
        self.warnings = 0
        # Require native PCM32 on USB and Float32 on the Windows shared path.
        dtype = "int32" if exclusive else "float32"
        settings = sd.WasapiSettings(exclusive=exclusive, explicit_sample_format=True)
        stream = sd.RawInputStream(device=index, samplerate=RATE, channels=2, dtype=dtype,
                                   callback=self.collect, extra_settings=settings)
        stack.callback(stream.close)
        stream.start()
        print(f"{self.name}: 48000 Hz stereo {dtype}", flush=True)

    def collect(self, data, count, timing, status):
        timed = self.timed
        if timed is not None:
            # Python 3.12 on Windows uses ~15.6 ms ticks for monotonic().
            # Timestamp both ends with QueryPerformanceCounter instead.
            arrived = time.perf_counter()
        if status:
            self.warnings += 1
        raw = bytes(data)
        self.frames.append(raw)
        if timed is not None:
            timed.append((arrived, raw))

    def check(self, phase, frequencies, reference):
        label = f"{phase}, {self.name}, warnings {self.warnings}"
        check_stereo(b"".join(tuple(self.frames)), frequencies, reference, self.exclusive, label)


def _delays(blocks, sent, exclusive):
    """Match the first callback containing each distinct tone after a quiet gap."""
    # Analyze only after transmission so signal processing cannot skew timing.
    # Mono markers have the same frequency on both sides. Use the left channel.
    samples = array("f")
    onsets = []
    last_loud = -1
    for arrived, raw in blocks:
        require(len(raw) % 8 == 0, "Incomplete stereo callback")
        values = array("i" if exclusive else "f", raw)[::2]
        if exclusive:
            values = array("f", (v / 2**31 for v in values))
        for i, value in enumerate(values, len(samples)):
            if abs(value) > 2**-14:
                if i - last_loud >= RATE // 20:  # At least 50 ms of silence.
                    onsets.append((arrived, i))
                last_loud = i
        samples.extend(values)

    delays = []
    for started, hz in sent:
        for arrived, index in onsets:
            delta = arrived - started
            if 0 <= delta <= .300 and tone_fraction(samples[index:index + RATE // 50], hz) > .55:
                # Count the actual block arrival, with no interpolation or
                # subtraction of presumed buffering or callback intervals.
                delays.append(delta * 1000)
                break
    return delays


def measure_delay(sender, clients):
    """Measure an open unity-gain Float32 loopback path. Returns ms per client."""
    require(clients and all(c.timed is None for c in clients), "Expected idle capture clients")
    bursts = {20 + 20*i: 900 + 300*i for i in range(8)}
    packets = {hz: tone((hz, hz), .25) for hz in bursts.values()}
    # Keep the adaptive buffer live between bursts with a signal below
    # the onset threshold, so this measures steady-state delivery.
    quiet = tone((200, 200), 2 ** -20)
    records = [deque(maxlen=4096) for _ in clients]
    sent = []
    try:
        for client, blocks in zip(clients, records):
            client.timed = blocks
        deadline = time.perf_counter()
        packet = quiet
        for block in range(200):
            if block in bursts:
                hz = bursts[block]
                packet = packets[hz]
                sent.append((time.perf_counter(), hz))
            elif block % 20 == 5:
                packet = quiet
            sender.sendall(packet)
            deadline += .010
            time.sleep(max(0, deadline - time.perf_counter()))
    finally:
        for client in clients:
            client.timed = None

    results = {}
    for client, blocks in zip(clients, records):
        require(len(blocks) < blocks.maxlen, f"{client.name} timing buffer overflow")
        values = _delays(tuple(blocks), sent, client.exclusive)
        count = f"{len(values)}/{len(sent)}"
        require(values, f"{client.name} matched {count} local markers within 300 ms")
        print(f"Local TLS send to WASAPI callback, {client.name}, {count} markers, "
              f"min {min(values):.1f} ms, median {median(values):.1f} ms, "
              f"max {max(values):.1f} ms", flush=True)
        require(len(values) >= len(sent) - 1, f"{client.name} missed multiple timing markers")
        results[client.name] = values
    return results


def exercise(receiver, send, clients, measure=False):
    frames = queue.Queue(maxsize=12)
    receiver.listeners.add(frames)
    # Disable speech filters and use known gain to verify post-filter samples.
    receiver.controls.noise = receiver.controls.rumble = receiver.controls.gate = False
    receiver.controls.gain = -6
    stereo = (1000, 1500)

    def phase(name, sender, frequencies=(), muted=False, amplitude=.35):
        resuming = receiver.controls.muted and not muted
        receiver.set_muted(muted)
        if resuming and sender is not None:
            sender.resume()
        packet = tone(frequencies, amplitude) if frequencies else SILENCE
        expected = () if muted or sender is None else frequencies
        reference = (array("f", (x * 10 ** (-6 / 20) for x in array("f", packet))).tobytes()
                     if expected else SILENCE)
        deadline = time.perf_counter()
        for block in range(145):
            if block == 70:  # Flush startup, mute transitions and WASAPI buffering.
                for client in clients:
                    client.frames.clear()
                    client.warnings = 0
            if sender is not None:
                sender.sendall(packet)
                try:
                    processed = frames.get(timeout=2)
                except queue.Empty:
                    raise RuntimeError(f"{name}: no listener data") from None
                require(processed == reference, f"{name}: incorrect gain, precision or mute")
            else:
                require(receiver.peer is None and frames.empty(), "Phone still producing audio")
                processed = SILENCE
            require(len(processed) == 3840, "Expected 10 ms of stereo Float32")
            send(processed, reset=muted or sender is None)
            deadline += .010
            time.sleep(max(0, deadline - time.perf_counter()))
        for client in clients:
            client.check(name, expected, reference)

    try:
        with phone(receiver) as sender:
            phase("stereo", sender, stereo)
            phase("PC mute", sender, stereo, muted=True)
            phase("resume with swapped tones", sender, stereo[::-1])
            phase("digital silence", sender)
            phase("below one PCM16 step", sender, stereo, amplitude=2 ** -17)
            if measure:
                # The standalone harness forwards listener data to its own
                # helper pipe. A running Studio app already does this itself.
                class Forward:
                    @staticmethod
                    def sendall(block):
                        sender.sendall(block)
                        processed = frames.get(timeout=2)
                        require(processed == block, "Latency test requires unfiltered unity gain")
                        send(processed)

                receiver.controls.gain = 0
                try:
                    measure_delay(Forward, clients)
                finally:
                    receiver.controls.gain = -6
        until = time.perf_counter() + 2
        while receiver.peer is not None and time.perf_counter() < until:
            time.sleep(.01)
        phase("phone disconnected", None)
    finally:
        receiver.listeners.discard(frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("helper", type=Path, nargs="?", help="Trusted local airmic-usb.exe")
    mode.add_argument("--live-cadence", type=int, metavar="SECONDS",
                      help="Count frames on the existing Studio input without attaching a device")
    parser.add_argument("--timeout", type=int, help="Seconds per attach or detach step (default 35)")
    parser.add_argument("--exclusive", action="store_true", help="Also test native PCM32 capture")
    parser.add_argument("--measure-delay", action="store_true", help="Time local TLS send to WASAPI callback")
    parser.add_argument("--low-latency", action="store_true", help="Test adaptive fast-start USB buffering")
    args = parser.parse_args()
    if args.live_cadence is not None:
        if args.timeout is not None or args.exclusive or args.measure_delay or args.low_latency:
            parser.error("--live-cadence cannot be combined with helper options")
        if sys.platform != "win32" or args.live_cadence < 1:
            parser.error("--live-cadence requires Windows and a positive duration in seconds")
        import sounddevice as sd
        return live_cadence(sd, args.live_cadence)

    if args.timeout is None:
        args.timeout = 35
    exe = args.helper.resolve()
    if sys.platform != "win32" or not exe.is_file() or exe.suffix.lower() != ".exe" or args.timeout < 1:
        parser.error("Use Windows, a local helper EXE and a positive timeout")

    import sounddevice as sd
    from receiver import Receiver

    require(not endpoints(sd), "An AirMic endpoint already exists. Refusing to open it.")
    receiver = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.0/8"), 0)
    try:
        print("USB buffering:", "adaptive" if args.low_latency else "normal")
        with attach(exe, args.timeout, args.low_latency) as send:
            device = wait_for_device(sd, True, args.timeout)
            with ExitStack() as stack:
                clients = [Client(sd, device, stack, i) for i in (1, 2)]
                exercise(receiver, send, clients, args.measure_delay)
            if args.exclusive:
                with ExitStack() as stack:
                    exercise(receiver, send, [Client(sd, device, stack, 1, exclusive=True)], args.measure_delay)
    finally:
        receiver.close()
        wait_for_device(sd, False, args.timeout)
    print("PASS: stereo USB capture on two Float32 shared WASAPI clients"
          + (" and one PCM32 exclusive client." if args.exclusive else "."))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"FAIL: {exc}")
