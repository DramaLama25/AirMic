"""Foreground phone discovery and explicit, two-screen approval for Studio."""
import ipaddress
import secrets
import select
import socket
import threading
import time

PORT = 48767
QUERY = b"AirMic2?"
JOIN = b"J".ljust(33)
WINDOW = 30


class Request:
    def __init__(self, source):
        self.source = source
        self.code = f"{secrets.randbelow(1_000_000):06}"
        self.deadline = time.monotonic() + WINDOW
        self.checked = False
        self.approved = False


class Nearby:
    """One short-lived request per receiver. All transitions use audio_lock.

    A UDP response is public. It conveys no authority to open the microphone.
    Both users compare the pinned certificate suffix and the per-request code.
    No untrusted text is rendered and no request opens a modal dialog.
    """
    def __init__(self, owner):
        self.owner = owner
        self.public = owner.pair.rsplit("|", 1)[0].encode("ascii")
        self.tag = self.public[-12:].decode().upper()
        self.pending = None
        self.retry_source = None
        self.retry_after = 0
        self.recent_replies = {}
        self.stop = threading.Event()
        self.worker = None

    def start(self):
        self.worker = threading.Thread(target=self._serve, daemon=True)
        self.worker.start()

    def close(self):
        self.stop.set()
        if self.worker:
            self.worker.join(timeout=1)

    def idle(self):
        pc = self.owner
        return not (pc.closed or pc.phone or pc.discovery or pc.download or self.stop.is_set())

    def can_request(self, source, now):
        return (self.idle() and not self.pending
                and (source != self.retry_source or now >= self.retry_after))

    def reply(self, packet, peer):
        if packet != QUERY or peer[1] < 1024:
            return None
        addr = ipaddress.ip_address(peer[0])
        subnet = self.owner.subnet
        if addr not in subnet or addr in (subnet.network_address, subnet.broadcast_address):
            return None
        now = time.monotonic()
        with self.owner.audio_lock:
            if not self.can_request(peer[0], now):
                return None
            # Bound replies per source and overall. Synchronized queries on
            # two phones must not indefinitely starve the second phone.
            self.recent_replies = {ip: end for ip, end in self.recent_replies.items() if end > now}
            if peer[0] in self.recent_replies or len(self.recent_replies) >= 8:
                return None
            self.recent_replies[peer[0]] = now + .9
            return self.public

    def _serve(self):
        pc = self.owner
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listen, \
                    socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as send:
                # Windows receives limited broadcasts on a wildcard socket.
                # Only reply to the selected subnet, using its local address.
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    listen.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                listen.bind(("", PORT))
                send.bind((pc.address, 0))
                listen.settimeout(.25)
                while not self.stop.is_set():
                    try:
                        packet, peer = listen.recvfrom(256)
                        data = self.reply(packet, peer)
                        if data:
                            send.sendto(data, peer)
                    except (TimeoutError, ConnectionResetError, ConnectionRefusedError):
                        continue
                    except OSError as exc:
                        # Windows reports oversized UDP as WSAEMSGSIZE.
                        if getattr(exc, "winerror", None) != 10040:
                            raise
        except OSError:
            # Port busy or multicast blocked. QR and PIN stay independent.
            pass

    def decide(self, request, allow):
        with self.owner.audio_lock:
            if request is None or self.pending is not request:
                return
            if not allow:
                self.pending = None
                self.retry_source = request.source
                self.retry_after = time.monotonic() + 5
            elif request.checked and self.idle() and time.monotonic() < request.deadline:
                request.approved = True

    def _wait(self, phone, request):
        # Remove stale dialogs promptly on cancel. Never treat a disconnect
        # or a premature second byte as confirmation.
        phone.settimeout(1)
        while time.monotonic() < request.deadline:
            with self.owner.audio_lock:
                if self.pending is not request or not self.idle():
                    break
                if request.approved:
                    self.pending = None
                    return b"P" + self.owner.token.encode("ascii")
            if phone.pending() or select.select([phone], [], [], .1)[0]:
                if request.checked or phone.recv(1) != b"Y":
                    break
                with self.owner.audio_lock:
                    request.checked = True
        return b"N"

    def join(self, phone, source):
        with self.owner.audio_lock:
            if not self.can_request(source, time.monotonic()):
                return b"N"
            request = self.pending = Request(source)
        try:
            phone.sendall(b"V" + request.code.encode("ascii"))
            return self._wait(phone, request)
        finally:
            with self.owner.audio_lock:
                if self.pending is request:
                    self.pending = None
                    self.retry_source = source
                    self.retry_after = time.monotonic() + 1
