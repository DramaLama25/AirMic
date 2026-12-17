r"""Manual Windows integration test. Run only on a PC prepared for USB/IP.

    python pc/test_usb_hardware.py C:\path\to\airmic-usb.exe

Requires the receiver's Python dependencies and rnnoise.dll beside audio.py.
Close other AirMic sessions first. The helper temporarily attaches a USB mic.
Only synthetic tones travel over loopback. Nothing is played or saved. The test
never requests the default input and never changes Windows privacy or volume.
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
import subprocess
import sys
import threading
import time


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
    deadline = time.monotonic() + timeout
    while True:
        matches = endpoints(sd)
        if not present and not matches:
            print("Detached: no AirMic WASAPI endpoint remains.", flush=True)
            return
        if present and matches:
            require(len(matches) == 1, "Ambiguous AirMic endpoints. Refusing capture.")
            device = matches[0]
            inputs = device["max_input_channels"]
            outputs = device["max_output_channels"]
            print(f"AirMic WASAPI #{device['index']}: {inputs} in, {outputs} out, "
                  f"default {device['default_samplerate']:g} Hz", flush=True)
            # PortAudio can advertise a two-channel maximum for a mono
            # Windows endpoint. Verify the actual mono stream in Client.
            require(inputs >= 1 and outputs == 0, "Expected capture with no playback")
            return device
        if time.monotonic() >= deadline:
            raise RuntimeError("AirMic input did not appear" if present else
                               "AirMic still enumerates after helper exit. Check USB/IP attachment.")
        time.sleep(.5)


@contextmanager
def attach(exe, timeout):
    # Inherit stderr for the helper's driver diagnostics. An asynchronous read
    # lets us bound startup even if the driver never completes the attachment.
    ready = queue.Queue()
    child = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             bufsize=0, creationflags=subprocess.CREATE_NO_WINDOW)

    def read_status():
        for line in child.stdout:
            if re.fullmatch(rb"READY [0-9]+", line.strip()):
                ready.put(int(line.split()[1]))
        ready.put(None)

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

    def send(block):
        if not failures.empty():
            raise failures.get()
        try:
            pending.put(block, timeout=2)
        except queue.Full:
            raise RuntimeError("Helper stopped consuming PCM") from None

    writer = threading.Thread(target=feed, daemon=True)
    try:
        threading.Thread(target=read_status, daemon=True).start()
        try:
            port = ready.get(timeout=timeout)
        except queue.Empty:
            raise RuntimeError("Timed out waiting for helper READY") from None
        require(port is not None, f"Helper exited before READY (status {child.poll()})")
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
    address, port, pin = receiver.pair.split("|")[1:4]
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE  # Authenticate the exact session certificate below.
    with socket.create_connection((address, int(port)), timeout=3) as raw:
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with context.wrap_socket(raw) as tls:
            actual = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
            require(hmac.compare_digest(actual, pin), "Unexpected receiver certificate")
            tls.sendall((receiver.token + "\n").encode("ascii"))
            require(tls.recv(1) == b"Y", "Receiver rejected the synthetic phone")
            yield tls


class Client:
    """Keep only a short in-memory window of this explicitly selected input."""

    def __init__(self, sd, device, stack, number):
        index = device["index"]
        require(isinstance(index, int) and index >= 0, "Refusing an implicit input device")
        self.name = f"client {number}"
        self.frames = deque(maxlen=256)
        self.warnings = 0
        failures = []
        # Shared mode normally uses float32. Some Windows drivers accept only
        # their mix rate or one sample format. Do not retry on a different mic.
        for rate in dict.fromkeys((48000, round(device["default_samplerate"]))):
            if not 8000 <= rate <= 192000:
                continue
            for dtype, code, scale in (("float32", "f", 1), ("int16", "h", 32768),
                                        ("int32", "i", 2147483648)):
                stream = None
                try:
                    stream = sd.RawInputStream(device=index, samplerate=rate, channels=1,
                                               dtype=dtype, callback=self.collect,
                                               extra_settings=sd.WasapiSettings(exclusive=False))
                    stream.start()
                except (sd.PortAudioError, ValueError) as error:
                    if stream is not None:
                        stream.close()
                    failures.append(f"{rate} Hz/{dtype}: {error}")
                    continue
                stack.callback(stream.close)
                self.rate, self.code, self.scale = rate, code, scale
                print(f"{self.name}: shared {rate} Hz {dtype}", flush=True)
                return
        raise RuntimeError(f"{self.name}: no usable shared format. Check desktop mic permissions "
                           "and the endpoint format.\n" + "\n".join(failures))

    def collect(self, data, count, timing, status):
        if status:
            self.warnings += 1
        self.frames.append(bytes(data))

    def check(self, phase, frequency):
        samples = array(self.code, b"".join(tuple(self.frames)))
        require(len(samples) >= self.rate * .4, f"{phase}: {self.name} received too few samples")
        values = [v / self.scale for v in samples]
        peak = max(map(abs, values))
        rms = math.sqrt(sum(x * x for x in values) / len(values))
        detail = f"{phase}, {self.name}: RMS {rms:.6f}, peak {peak:.6f}, warnings {self.warnings}"
        if not frequency:
            print(detail, flush=True)
            # The receiver must send exact zeros. Allow two PCM16 steps of
            # quantization noise from the Windows shared-mode format conversion.
            require(peak <= 2 / 32768, f"{phase}: unexpected signal during silence")
            return

        # Measure energy at the expected frequency in independent 20 ms windows.
        # Both tones complete an integer number of cycles in each window. A
        # phase jump at a USB packet boundary cannot cancel the whole recording.
        size = round(self.rate * .02)
        angles = [2 * math.pi * frequency * i / self.rate for i in range(size)]
        cosine = [math.cos(a) for a in angles]
        sine = [math.sin(a) for a in angles]
        energy = 0
        for start in range(0, len(values) - size + 1, size):
            window = values[start:start + size]
            energy += math.sumprod(window, cosine) ** 2 + math.sumprod(window, sine) ** 2
        fraction = 2 * energy / max(1e-20, size * len(values) * rms * rms)
        print(f"{detail}, {frequency} Hz energy {fraction:.1%}", flush=True)
        require(.005 < rms < .8 and fraction > .70, f"{phase}: missing or distorted {frequency} Hz tone")


def exercise(receiver, send, clients):
    frames = queue.Queue(maxsize=12)
    receiver.listeners.add(frames)
    # A speech denoiser may suppress pure test tones. Use a known gain change
    # to prove the pipe receives the processed signal, not the sender's bytes.
    receiver.controls.noise = receiver.controls.rumble = False
    receiver.controls.gain = -6
    silence = bytes(960)

    def phase(name, sender, hz, muted=False):
        receiver.controls.muted = muted
        packet = array("h", (round(12000 * math.sin(2 * math.pi * hz * i / 48000))
                             for i in range(480))).tobytes()
        expected = 0 if muted or sender is None else hz
        deadline = time.monotonic()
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
                if expected:
                    require(processed != silence and processed != packet, "Receiver gain not applied")
                else:
                    require(processed == silence, "Receiver did not send exact digital silence")
            else:
                require(receiver.peer is None and frames.empty(), "Phone still producing audio")
                processed = silence
            require(len(processed) == len(silence), "Expected a 10 ms block of mono PCM16")
            send(processed)
            deadline += .010
            time.sleep(max(0, deadline - time.monotonic()))
        for client in clients:
            client.check(name, expected)

    try:
        with phone(receiver) as sender:
            phase("tone", sender, 1000)
            phase("PC mute", sender, 1000, muted=True)
            phase("resume", sender, 1500)
            phase("digital silence", sender, 0)
            phase("second tone", sender, 1000)
        until = time.monotonic() + 2
        while receiver.peer is not None and time.monotonic() < until:
            time.sleep(.01)
        phase("phone disconnected", None, 0)
    finally:
        receiver.listeners.discard(frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("helper", type=Path, help="Trusted local airmic-usb.exe")
    parser.add_argument("--timeout", type=int, default=35, help="Seconds per attach or detach step")
    args = parser.parse_args()
    exe = args.helper.resolve()
    if sys.platform != "win32" or not exe.is_file() or exe.suffix.lower() != ".exe" or args.timeout < 1:
        parser.error("Use Windows, a local helper EXE and a positive timeout")

    import sounddevice as sd
    from receiver import Receiver

    require(not endpoints(sd), "An AirMic endpoint already exists. Refusing to open it.")
    receiver = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.0/8"), 0)
    try:
        with attach(exe, args.timeout) as send:
            device = wait_for_device(sd, True, args.timeout)
            with ExitStack() as stack:
                clients = [Client(sd, device, stack, 1)]
                try:
                    clients.append(Client(sd, device, stack, 2))
                except RuntimeError as error:
                    print(f"SKIP simultaneous client: {error}", flush=True)
                exercise(receiver, send, clients)
    finally:
        receiver.close()
        wait_for_device(sd, False, args.timeout)
    print(f"PASS: synthetic phone through USB/IP to {len(clients)} shared WASAPI client(s).")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"FAIL: {exc}")
