"""Opt-in local USB microphone. The phone and WAV listeners stay independent."""
from collections import deque
import os
from pathlib import Path
import subprocess
import threading
import time

from endpoint import studio_present


HELPER = Path(__file__).with_name("airmic-usb.exe")
SILENCE = bytes(480 * 2 * 4)  # 10 ms of 48 kHz stereo Float32 LE.
START_TIMEOUT = 30
DETACH_TIMEOUT = 5
WRITE_TIMEOUT = 2


def available():
    base = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles")
    return bool(base) and HELPER.is_file() and (Path(base) / "USBip" / "usbip.exe").is_file()


def ready_port(hello):
    """Reject the mono PCM16 helper before writing any Float32 samples."""
    command, _, rest = hello.rstrip(b"\r\n").partition(b" ")
    value, _, encoding = rest.partition(b" ")
    if (hello.endswith(b"\n") and command == b"READY" and encoding == b"F32LE2/2"
            and value.isdigit() and int(value) <= 255):
        return int(value)
    return None


def _spawn(low_latency):
    # Use the packaged absolute path and the current user's token. Never run
    # a shell, ask for elevation, or search PATH for the helper.
    args = [str(HELPER)]
    if low_latency:
        args.append("--low-latency")
    return subprocess.Popen(args, bufsize=0, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=subprocess.CREATE_NO_WINDOW)


class UsbMic:
    # A rapid sequence of menu selections must let the previous device detach
    # before the next helper attaches. Only worker threads take this lock.
    _device = threading.Lock()

    def __init__(self, receiver, low_latency=False):
        self.receiver = receiver
        self.low_latency = low_latency
        self.state = "missing"
        self.error = ""
        self._stop = threading.Event()
        self._closed = False
        self._attached = False
        self._wake = threading.Event()
        self._frames = deque(maxlen=6)
        self._generation = object()
        self._writing_since = None
        if available():
            self.state = "starting"
            receiver.listeners.add(self)
            # Keep the unpacked PyInstaller files alive until detach finishes,
            # without waiting for the child in a Tk event handler.
            try:
                threading.Thread(target=self._run, name="AirMic USB", daemon=False).start()
            except RuntimeError as exc:
                self.close()
                self.state = "failed"
                self.error = str(exc)

    def put_nowait(self, block):
        """Receiver listener. Never perform pipe I/O on the phone thread."""
        generation = self._generation
        if self.state != "ready" or self._stop.is_set() or self.receiver.controls.muted:
            return
        # A partial block would permanently shift the helper stream.
        if len(block) != len(SILENCE):
            self.silence()
            return
        # A deque drops the oldest block on overflow. Keep the phone's start
        # time so a quick reconnect from the same IP cannot replay old speech.
        self._frames.append((generation, self.receiver.started, time.monotonic(), block))
        self._wake.set()

    def silence(self):
        # Even a mute/unmute between two worker ticks must flush old samples.
        self._generation = object()
        self._frames.clear()
        self._wake.set()

    def close(self):
        self._closed = True
        self._stop_stream()

    def _stop_stream(self):
        self.receiver.listeners.discard(self)
        self._stop.set()
        self.silence()

    def _write(self, stream, block):
        self._writing_since = time.monotonic()
        if stream.write(block) != len(block):
            raise OSError("Incomplete PCM write")
        self._writing_since = None

    def _pump(self, child, done):
        """Read the attach acknowledgement and stream post-filter PCM."""
        try:
            hello = child.stdout.readline(64)
            if ready_port(hello) is None:
                return
            if self._stop.is_set():
                return
            self._attached = True
            # A USB control request proves enumeration began. Wait for
            # Windows to actually expose a recording device before "ready".
            while not studio_present():
                if self._stop.wait(.2):
                    return
            generation = self._generation
            session = None
            self.state = "ready"
            receiver = self.receiver
            while not self._stop.is_set():
                # Dequeue first. A reconnect or unmute can produce a new
                # block between sampling the session and reading the queue.
                try:
                    frame = self._frames.popleft()
                except IndexError:
                    frame = None
                live = receiver.peer and not receiver.controls.muted and not receiver.closed
                current = receiver.started if live else None
                latest = self._generation
                if generation is not latest or (session is not None and current != session):
                    self._write(child.stdin, b"R" + SILENCE)
                generation = latest
                session = current
                if frame is None:
                    # Check for a phone disconnect even with no incoming data.
                    self._wake.wait(.010)
                    self._wake.clear()
                    continue
                token, started, received, block = frame
                if (token is generation is self._generation and started == session == receiver.started
                        and time.monotonic() - received < .1 and receiver.peer
                        and not receiver.closed and not receiver.controls.muted and not self._stop.is_set()):
                    self._write(child.stdin, b"F" + block)
            self._write(child.stdin, b"R" + SILENCE)
        except (OSError, ValueError):
            # A closed pipe or helper exit is reported once by the supervisor.
            pass
        finally:
            child.stdin.close()
            done.set()

    def _read_error(self, stream):
        # Drain stderr independently so a noisy startup cannot fill the pipe.
        # Only retain a short diagnostic for the user's Details button.
        tail = b""
        while chunk := stream.read(1024):
            tail = (tail + chunk)[-2048:]
        self.error = tail.decode("utf-8", errors="replace").strip()

    def _run(self):
        timeout_error = ""
        try:
            with self._device:
                if self._stop.is_set():
                    return
                with _spawn(self.low_latency) as child:
                    done = threading.Event()
                    errors = threading.Thread(target=self._read_error, args=(child.stderr,), daemon=True)
                    pump = threading.Thread(target=self._pump, args=(child, done), daemon=True)
                    errors.start()
                    pump.start()
                    deadline = time.monotonic() + START_TIMEOUT
                    while not self._stop.wait(.025):
                        if done.is_set() or child.poll() is not None:
                            break
                        now = time.monotonic()
                        writing = self._writing_since
                        if self.state == "starting" and now >= deadline:
                            timeout_error = ("Timed out waiting for the AirMic Studio recording input."
                                             if self._attached else "Timed out waiting for the USB helper to send READY.")
                            break
                        if writing is not None and now - writing > WRITE_TIMEOUT:
                            timeout_error = "Timed out sending audio to the USB helper."
                            break
                    self._stop_stream()
                    # Before READY the pump may be blocked reading stdout.
                    # Closing stdin also cancels this incomplete attachment.
                    if self.state == "starting":
                        child.stdin.close()
                    else:
                        done.wait(.25)
                    try:
                        child.wait(timeout=DETACH_TIMEOUT)
                    except subprocess.TimeoutExpired:
                        child.terminate()
                    pump.join(.5)
                    errors.join(.5)
        except OSError as exc:
            self.error = str(exc)
        finally:
            self._stop_stream()
            # Keep diagnostics from the helper when available. A silent
            # failure should still offer Details instead of Sound settings.
            if not self._closed and not self.error:
                if timeout_error:
                    self.error = timeout_error
                elif self.state == "starting":
                    self.error = "Missing or invalid READY response. Use the AirMic Studio Float32 USB helper."
                else:
                    self.error = "USB helper stopped unexpectedly."
            self.state = "closed" if self._closed else "failed"
