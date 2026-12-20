"""One local, disposable DeepFilterNet3 process per active Studio input."""
from pathlib import Path
import queue
import subprocess
import threading
import time

HELPER = Path(__file__).with_name("airmic-denoise.exe")
READY = b"READY DF3 48000 F32LE2 480\n"
BLOCK_BYTES = 480 * 2 * 4
START_TIMEOUT = 10
FRAME_TIMEOUT = .040
MAX_BACKLOG = .080


def available():
    return HELPER.is_file()


def _spawn():
    return subprocess.Popen([str(HELPER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def _terminate(child):
    if child is not None and child.poll() is None:
        try:
            child.terminate()
        except OSError:
            pass  # The worker may have exited concurrently.


class DeepFilter:
    """The receiver submits at most one frame and waits a bounded time.

    A helper thread owns both blocking pipes. It loads the model while the
    receiver continues processing with RNNoise. A failure is terminal for
    this worker so delayed replies can never be used for a later block.
    """
    def __init__(self):
        if not available():
            raise OSError("DeepFilterNet helper is missing.")
        self._requests = queue.SimpleQueue()
        self._replies = queue.SimpleQueue()
        self._ready = threading.Event()
        self._closed = threading.Event()
        self._started = time.monotonic()
        self._child = None
        self._error = ""
        self._reset = True
        self._backlog = 0.0
        threading.Thread(target=self._run, name="AirMic denoise", daemon=False).start()

    def _run(self):
        try:
            with _spawn() as child:
                self._child = child
                try:
                    if self._closed.is_set():
                        return
                    if child.stdout.readline(64) != READY:
                        raise ValueError("Invalid DeepFilterNet startup response.")
                    self._ready.set()
                    while (request := self._requests.get()) is not None:
                        child.stdin.write(request)
                        child.stdin.flush()
                        result = child.stdout.read(BLOCK_BYTES)
                        if len(result) != BLOCK_BYTES:
                            raise ValueError("Incomplete DeepFilterNet response.")
                        self._replies.put(result)
                finally:
                    _terminate(child)
                    self._child = None
        except (OSError, ValueError) as exc:
            self._error = str(exc) if isinstance(exc, ValueError) else "DeepFilterNet helper unavailable."
            self._replies.put(None)

    def reset(self):
        # The next command replaces all model history before consuming any
        # new samples. Keep the weights loaded during mute.
        self._reset = True
        self._backlog = 0.0

    def process(self, block):
        """Return one processed block, or None while starting."""
        if len(block) != BLOCK_BYTES:
            raise ValueError("Expected 10 ms of stereo Float32 audio")
        if self._error or self._closed.is_set():
            raise OSError(self._error or "DeepFilterNet stopped.")
        if not self._ready.is_set():
            if time.monotonic() - self._started > START_TIMEOUT:
                self.close()
                raise OSError("DeepFilterNet timed out during startup.")
            return None
        started = time.monotonic()
        self._requests.put((b"R" if self._reset else b"F") + block)
        self._reset = False
        try:
            result = self._replies.get(timeout=FRAME_TIMEOUT)
        except queue.Empty:
            self.close()
            raise OSError("DeepFilterNet timed out during processing.") from None
        if result is None:
            raise OSError(self._error)
        # A series of 15 ms responses never trips the per-frame timeout,
        # but adds half a second of TCP latency per second of live speech.
        self._check_speed(time.monotonic() - started)
        return result

    def _check_speed(self, elapsed):
        self._backlog = max(0.0, self._backlog + elapsed - .010)
        if self._backlog >= MAX_BACKLOG:
            self.close()
            raise OSError("DeepFilterNet could not keep up with live audio.")

    def close(self):
        if not self._closed.is_set():
            self._closed.set()
            self._requests.put(None)
            _terminate(self._child)
