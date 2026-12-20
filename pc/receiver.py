"""Local network transport for AirMic. Nothing connects to the internet."""
from collections import deque
from contextlib import closing
import datetime
import hmac
import ipaddress
import queue
import secrets
import socket
import socketserver
import ssl
import struct
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from audio import Controls, Filters, Playback, SILENCE

PORT = 48765
SHARE_SECONDS = 300
PRIVATE = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12")]


def networks():
    """Choose active home addresses. Avoid accidentally listening on a VPN."""
    stats = psutil.net_if_stats()
    found = {}
    for name, entries in psutil.net_if_addrs().items():
        if name not in stats or not stats[name].isup:
            continue
        if any(tag in name.lower() for tag in ("vpn", "vethernet", "virtual", "xray", "tailscale", "wireguard", "tun", "tap-")):
            continue
        for entry in entries:
            if entry.family == socket.AF_INET and any(ipaddress.ip_address(entry.address) in n for n in PRIVATE):
                subnet = ipaddress.ip_network((entry.address, entry.netmask), strict=False)
                found[f"{name}   /   {entry.address}"] = (entry.address, subnet)
    return found


def session_tls():
    """Make a unique identity per launch. The phone pins this exact certificate."""
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "AirMic")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=30)).sign(key, hashes.SHA256()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    # Python's TLS loader accepts a filename. Destroy the temporary PEM as
    # soon as the OS has loaded it. No Windows trust-store changes are needed.
    with tempfile.TemporaryDirectory() as folder:
        pem = Path(folder, "session.pem")
        pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) +
                        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
        ctx.load_cert_chain(str(pem))
    return ctx, cert.fingerprint(hashes.SHA256()).hex()


class Limited:
    """Only allow nearby devices and a handful of concurrent clients."""
    def verify_request(self, sock, addr):
        return ipaddress.ip_address(addr[0]) in self.subnet and self.slots.acquire(False)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class PhoneServer(Limited, socketserver.ThreadingTCPServer):
    daemon_threads = True


class WebServer(Limited, ThreadingHTTPServer):
    allow_reuse_address = False


def serve(server, subnet, owner):
    server.subnet = subnet
    server.slots = threading.BoundedSemaphore(6)
    server.owner = owner
    threading.Thread(target=server.serve_forever, args=(.1,), daemon=True).start()
    return server


def read_exact(sock, count):
    # TCP is a stream. Even a single small audio frame may arrive in pieces.
    buf = bytearray()
    while len(buf) < count:
        part = sock.recv(count - len(buf))
        if not part:
            raise EOFError
        buf.extend(part)
    return bytes(buf)


class Phone(socketserver.BaseRequestHandler):
    def handle(self):
        app = self.server.owner
        self.request.settimeout(5)
        try:
            with app.tls.wrap_socket(self.request, server_side=True) as phone:
                if not hmac.compare_digest(read_exact(phone, 33), (app.token + "\n").encode()):
                    phone.sendall(b"N")
                    return
                # Authenticate first so a stale QR cannot claim the single
                # live input. The six network slots also cover handshakes.
                if not app.exclusive.acquire(False):
                    phone.sendall(b"B")
                    return
                try:
                    with closing(Filters(app.controls)) as filters:
                        with app.audio_lock:
                            if app.closed:
                                return
                            app.phone = phone
                            app.started = time.monotonic()
                            app.peer = self.client_address[0]
                        phone.sendall(b"Y")
                        app.receive_audio(phone, filters)
                finally:
                    try:
                        with app.audio_lock:
                            app.phone = app.peer = None
                            app.clear_outputs()
                    finally:
                        # The next connection must work even if constructing
                        # or closing the previous filter chain failed.
                        app.exclusive.release()
        except (OSError, EOFError):
            # Disconnect, sleep, wrong protocol, or a stale pairing code.
            pass


class WaveBuffer:
    """Keep only the most recent 100 ms for one local player."""
    def __init__(self):
        self.frames = deque(maxlen=10)
        self.started = False

    def put_nowait(self, block):
        self.frames.append((time.monotonic(), block))

    def silence(self):
        self.frames.clear()
        self.started = False

    def read(self):
        now = time.monotonic()
        while self.frames and now - self.frames[0][0] >= .1:
            self.frames.popleft()
            self.started = False
        if not self.frames:
            self.started = False
        if not self.started and len(self.frames) < 3:
            return SILENCE
        self.started = True
        return self.frames.popleft()[1]


class Web(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        # URLs contain random access keys. Don't log them.
        pass

    def do_GET(self):
        app = self.server.owner
        if self.headers.get("Host") != "%s:%d" % self.server.server_address:
            return self.send_error(403)
        if (self.server is app.download and self.path == app.apk_path
                and time.monotonic() < app.apk_deadline and not app.closed):
            # Optional, temporary HTTP transfer on trusted Wi-Fi. Only the
            # public APK is available here, never a pairing token or audio.
            apk = Path(__file__).with_name("AirMic.apk").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.android.package-archive")
            self.send_header("Content-Disposition", 'attachment; filename="AirMic.apk"')
            self.send_header("Content-Length", str(len(apk)))
            self.end_headers()
            self.wfile.write(apk)
            return
        if self.server is not app.local or self.path != app.wave_path:
            return self.send_error(404)

        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        # 0xffffffff is used for unknown lengths in a non-seekable WAV stream.
        self.wfile.write(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 0xffffffff, b"WAVE",
                                     b"fmt ", 16, 1, 1, 48000, 96000, 2, 16, b"data", 0xffffffff))
        frames = WaveBuffer()
        with app.audio_lock:
            app.listeners.add(frames)
        try:
            # Pace the stream with a monotonic clock. For real audio, wait
            # for a short reserve so normal Wi-Fi jitter won't insert gaps.
            due = time.monotonic()
            while not app.closed:
                delay = due - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                due = max(due + .010, time.monotonic() - .02)
                # Never hold the audio lock during a potentially slow write.
                with app.audio_lock:
                    block = frames.read() if app.peer and not app.controls.muted else SILENCE
                self.wfile.write(block)
        except OSError:
            pass
        finally:
            with app.audio_lock:
                app.listeners.discard(frames)


class Receiver:
    def __init__(self, address, subnet, port=PORT):
        self.address, self.subnet = address, subnet
        self.playback = Playback()
        self.controls = Controls()
        self.exclusive = threading.Lock()
        self.audio_lock = threading.Lock()
        self.generation = 0
        self.tls, fingerprint = session_tls()
        self.token = secrets.token_hex(16)
        self.listeners = set()
        self.phone = self.peer = self.download = self.local = None
        self.closed = False
        self.server = serve(PhoneServer((address, port), Phone), subnet, self)
        self.port = self.server.server_address[1]
        # With port 0, let the OS choose each listener independently. An
        # adjacent port might already belong to a parallel test receiver.
        self.apk_port = port + 1 if 0 < port < 65535 else 0
        # This wire format is shared with Android Pairing.java. Localizing
        # separators, digits or the prefix would invalidate pairing.
        self.pair = f"AirMic1|{address}|{self.port}|{fingerprint}|{self.token}"
        self.wave_path = "/" + secrets.token_urlsafe(18) + ".wav"

    def clear_outputs(self):
        """Caller holds audio_lock. Flush USB and WAV queues together."""
        self.generation += 1
        self.playback.clear()
        for listener in tuple(self.listeners):
            silence = getattr(listener, "silence", None)
            if silence:
                silence()

    def set_muted(self, muted):
        with self.audio_lock:
            if self.controls.muted != muted:
                self.controls.muted = muted
                self.clear_outputs()

    def receive_audio(self, phone, filters):
        generation = self.generation
        while not self.closed:
            # Tag a block when its first bytes arrive. A mute transition
            # during a split read must invalidate the entire block.
            block = phone.recv(len(SILENCE))
            if not block:
                return
            current = self.generation
            if len(block) < len(SILENCE):
                block += read_exact(phone, len(SILENCE) - len(block))
            if current != self.generation:
                continue
            if generation != current:
                filters.reset()
                generation = current
            self.publish(filters.process(block), generation)

    def publish(self, processed, generation):
        with self.audio_lock:
            if self.closed or generation != self.generation:
                return
            if self.controls.muted:
                processed = SILENCE
            self.playback.push(processed)
            for listener in tuple(self.listeners):
                try:
                    listener.put_nowait(processed)
                except queue.Full:
                    pass

    def stream_url(self):
        if not self.local:
            self.local = serve(WebServer(("127.0.0.1", 0), Web),
                               ipaddress.ip_network("127.0.0.1/32"), self)
        return f"http://127.0.0.1:{self.local.server_port}{self.wave_path}"

    def share_apk(self):
        self.stop_sharing()
        self.apk_path = "/" + secrets.token_urlsafe(16) + "/AirMic.apk"
        # A modal dialog or busy UI may delay the countdown's cleanup tick.
        self.apk_deadline = time.monotonic() + SHARE_SECONDS
        self.download = serve(WebServer((self.address, self.apk_port), Web), self.subnet, self)
        return f"http://{self.address}:{self.download.server_port}{self.apk_path}"

    def stop_sharing(self):
        if self.download:
            server = self.download
            self.download = None
            server.shutdown()
            server.server_close()

    def close(self):
        with self.audio_lock:
            self.closed = True
            phone = self.phone
            self.clear_outputs()
        if phone:
            try:
                phone.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.stop_sharing()
        for server in (self.local, self.server):
            if server:
                server.shutdown()
                server.server_close()
        self.playback.select(None)
