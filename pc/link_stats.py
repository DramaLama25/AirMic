"""Per-call observations. TLS probe time is not end-to-end microphone delay."""
from collections import deque
import secrets
import socket
import threading
from time import perf_counter

INTERVAL = 1.0
REPLY_TIMEOUT = 1.5
MAX_AGE = 3.0
LOSS_WINDOW = 5.0
UDP_FRESHNESS = .5


class LinkStats:
    def __init__(self):
        self._closed = threading.Event()
        self._companion = threading.Lock()
        self._lock = threading.Lock()
        self._probe = self._format = None
        self._setup = True
        self._sequence = None
        # The phone sends 100 packets/s. Keep a hard cap even if an
        # authenticated sender runs too fast or the UI never polls.
        self._packets = deque(maxlen=1024)

    def close(self):
        # Wake a sleeping companion without waiting on the network.
        self._closed.set()

    def set_channels(self, channels):
        """A current PCM frame describes its channel count more directly than a ping."""
        if channels not in (0, 1, 2):
            raise ValueError("Invalid channel count")
        with self._lock:
            self._format = perf_counter(), channels

    def restart_sequence(self):
        # PC unmute deliberately invalidates in-flight datagrams. Keep the
        # previous observations but never count a gap across that boundary.
        with self._lock:
            self._setup = False
            self._sequence = None

    def _expire(self, now):
        while self._packets and self._packets[0][0] <= now - LOSS_WINDOW:
            self._packets.popleft()
        if not self._packets:
            self._sequence = None

    def packet(self, sequence, mode, arrived):
        """Only authenticated, usable UDP packets, before counting any recovery copies."""
        with self._lock:
            self._expire(arrived)
            if self._setup and mode == 0:
                return  # Ignore silence probes and initial route setup.
            self._setup = False
            if self._sequence is None:
                missing = 0
            elif sequence <= self._sequence:
                return  # Duplicate or too late for playout.
            else:
                missing = sequence - self._sequence - 1
            self._sequence = sequence
            previous = self._packets[-1][0] if self._packets else arrived
            self._packets.append((arrived, missing, previous))

    def snapshot(self):
        """Return effective channels, companion TLS RTT in ms, and pre-recovery loss in %."""
        with self._lock:
            if self._closed.is_set():
                return None, None, None
            now = perf_counter()
            channels, rtt, loss = None, None, None
            if self._probe and now - self._probe[0] < MAX_AGE:
                _, channels, rtt = self._probe
            if self._format and now - self._format[0] < MAX_AGE:
                channels = self._format[1]
            self._expire(now)
            # A healthy TLS probe does not imply UDP audio is arriving.
            # Keep the sequence for a short outage so its gap is counted.
            if self._packets and now - self._packets[-1][0] < UDP_FRESHNESS:
                lost = sum(missing for _, missing, _ in self._packets)
                # Only the oldest surviving gap can straddle the window.
                # Estimate send times evenly between its bounding packets.
                # Otherwise an entire long dropout ages out all at once.
                end, gap, start = self._packets[0]
                cutoff = now - LOSS_WINDOW
                if gap and start < cutoff < end:
                    elapsed = (cutoff - start) / (end - start)
                    lost -= min(gap, int((gap + 1) * elapsed))
                loss = 100.0 * lost / (len(self._packets) + lost)
            return channels, rtt, loss

    def watch(self, phone):
        """Run exclusively on the already authenticated companion handler."""
        if self._closed.is_set() or not self._companion.acquire(blocking=False):
            phone.sendall(b"N" if self._closed.is_set() else b"B")
            return
        try:
            phone.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            while not self._closed.is_set():
                request = secrets.token_bytes(4)
                phone.settimeout(REPLY_TIMEOUT)
                started = perf_counter()
                phone.sendall(b"Q" + request)
                # Bound the entire reply, even for one byte at a time.
                reply = bytearray()
                while len(reply) < 6:
                    left = started + REPLY_TIMEOUT - perf_counter()
                    if left <= 0 or self._closed.is_set():
                        return
                    phone.settimeout(min(.2, left))
                    try:
                        data = phone.recv(6 - len(reply))
                    except TimeoutError:
                        continue
                    if not data:
                        return
                    reply.extend(data)
                arrived = perf_counter()
                if (arrived - started > REPLY_TIMEOUT or reply[:5] != b"L" + request
                        or reply[5] > 2):
                    return
                with self._lock:
                    self._probe = arrived, reply[5], (arrived - started) * 1000
                self._closed.wait(max(0, started + INTERVAL - perf_counter()))
        finally:
            with self._lock:
                self._probe = None
            self._companion.release()
