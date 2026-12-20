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
import pcm_stream
import wireless
from link_stats import LinkStats
from nearby import JOIN, Nearby, PORT as DISCOVERY_PORT
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from audio import Controls, Filters, Playback, RATE, SILENCE

PORT = 48765
SHARE_SECONDS = 300
DISCOVERY_SECONDS = 90
# WAVE_FORMAT_IEEE_FLOAT, 2 interleaved channels, 32 bits per sample.
# WAVEFORMATEX includes cbSize. Non-PCM WAVE files include a fact chunk.
# Lengths and sample count are unknown until this live stream ends.
WAVE_HEADER = struct.pack(
    "<4sI4s4sIHHIIHHH4sII4sI", b"RIFF", 0xffffffff, b"WAVE",
    b"fmt ", 18, 3, 2, RATE, RATE * 8, 8, 32, 0,
    b"fact", 4, 0xffffffff, b"data", 0xffffffff)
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
                auth = read_exact(phone, 33)
                if auth == JOIN and app.nearby:
                    phone.sendall(app.nearby.join(phone, self.client_address[0]))
                    return
                if auth.startswith(b"P"):
                    phone.sendall(app.redeem(auth[1:]))
                    return
                if not hmac.compare_digest(auth[:32], app.token.encode()):
                    phone.sendall(b"N")
                    return
                kind = auth[32:]
                if kind == b"L":
                    app.remote_stats(phone, self.client_address[0], read_exact(phone, 16))
                    return
                # The fixed suffix distinguishes framed PCM from legacy
                # Float32 and leaves old receivers able to reject it with N.
                version = read_exact(phone, 16) if kind == b"X" else None
                if kind == b"X" and version not in (pcm_stream.LOGIN, pcm_stream.LEGACY_LOGIN):
                    phone.sendall(b"N")
                    return
                if kind not in (b"\n", b"U", b"X"):
                    reply = app.remote_noise(kind, read_exact(phone, 16))
                    phone.sendall(reply)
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
                            app.stats = LinkStats()
                            app.phone = phone
                            initial_revision = app.mute_revision
                            app.stream_bits = None if kind == b"X" else 32
                            if kind != b"U":
                                app.started = time.monotonic()
                                app.peer = self.client_address[0]
                            app.control_key = secrets.token_bytes(16)
                            app.discovery = None
                            if app.nearby:
                                app.nearby.pending = None
                        if kind == b"U":
                            wireless.receive(app, phone, filters, self.client_address[0])
                            return
                        framed = kind == b"X"
                        phone.sendall((b"X" if framed else b"F") + app.control_key)
                        resume = pcm_stream.Resume(initial_revision, version == pcm_stream.LOGIN)
                        app.receive_audio(phone, filters, framed=framed, resume=resume)
                finally:
                    try:
                        with app.audio_lock:
                            app.stats.close()
                            app.phone = app.peer = None
                            app.using_opus = False
                            app.stream_bits = 32
                            app.control_key = None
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


class Invitation:
    """Short opt-in pairing window for phones without camera access."""
    def __init__(self, pair):
        # Announce the public certificate fingerprint only. Users compare
        # the displayed suffix before entering a one-time PIN over pinned TLS.
        public, _ = pair.rsplit("|", 1)
        self.payload = public.encode("ascii")
        self.tag = public[-12:].upper()
        self.pin = f"{secrets.randbelow(100_000_000):08d}"
        self.deadline = time.monotonic() + DISCOVERY_SECONDS
        self.remaining = 5

    def active(self):
        return self.remaining > 0 and time.monotonic() < self.deadline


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
            self.send_header("Content-Disposition", 'attachment; filename="AirMic-Studio.apk"')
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
        self.wfile.write(WAVE_HEADER)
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
        self.stats = LinkStats()
        self.exclusive = threading.Lock()
        self.audio_lock = threading.Lock()
        self.generation = 0
        self.mute_revision = 0
        self.tls, fingerprint = session_tls()
        self.token = secrets.token_hex(16)
        self.control_key = None
        self.discovery = None
        self.listeners = set()
        self.phone = self.peer = self.download = self.local = None
        self.using_opus = False
        self.stream_bits = 32
        self.closed = False
        self.nearby = None
        self.server = serve(PhoneServer((address, port), Phone), subnet, self)
        self.port = self.server.server_address[1]
        # With port 0, let the OS choose each listener independently. An
        # adjacent port might already belong to a parallel test receiver.
        self.apk_port = port + 1 if 0 < port < 65535 else 0
        # This wire format is shared with Android Pairing.java. Localizing
        # separators, digits or the prefix would invalidate pairing.
        self.pair = f"AirMic2|{address}|{self.port}|{fingerprint}|{self.token}"
        self.wave_path = "/" + secrets.token_urlsafe(18) + ".wav"

    def enable_nearby(self):
        if not self.nearby and not self.closed:
            self.nearby = Nearby(self)
            self.nearby.start()

    def remote_noise(self, command, key):
        """Only the currently streaming phone gets this control key."""
        with self.audio_lock:
            if (self.closed or self.control_key is None or
                    not hmac.compare_digest(key, self.control_key)):
                return b"N"
            if command in (b"0", b"1"):
                self.controls.noise = command == b"1"
            elif command != b"?":
                return b"N"
            return b"1" if self.controls.noise else b"0"

    def remote_stats(self, phone, peer, key):
        # Snapshot this call's object while authenticated. No socket I/O
        # runs under the audio lock or in the phone's capture handler.
        with self.audio_lock:
            valid = (not self.closed and self.peer == peer and self.control_key is not None
                     and hmac.compare_digest(key, self.control_key))
            stats = self.stats
        if valid:
            stats.watch(phone)
        else:
            phone.sendall(b"N")

    def discover(self):
        with self.audio_lock:
            if self.closed or self.peer:
                return None
            if self.nearby:
                self.nearby.pending = None
            invite = self.discovery = Invitation(self.pair)
        threading.Thread(target=self._announce, args=(invite,), daemon=True).start()
        return invite

    def _announce(self, invite):
        # Bind to the interface selected by the user. No wildcard listener
        # or permanent background broadcast. QR pairing stays available.
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as beacon:
                beacon.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                beacon.bind((self.address, 0))
                address = str(self.subnet.broadcast_address)
                while self.discovery is invite and invite.active() and not self.closed:
                    beacon.sendto(invite.payload, (address, DISCOVERY_PORT))
                    time.sleep(1)
        except OSError:
            invite.remaining = 0

    def cancel_discovery(self):
        with self.audio_lock:
            self.discovery = None

    def redeem(self, value):
        with self.audio_lock:
            invite = self.discovery
            if self.closed or self.peer or not invite or not invite.active():
                return b"N"
            invite.remaining -= 1
            if not hmac.compare_digest(value, invite.pin.encode().ljust(32)):
                return b"N"
            self.discovery = None
            return b"P" + self.token.encode()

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
                self.mute_revision += 1
                self.clear_outputs()

    def receive_audio(self, phone, filters, framed=False, resume=None):
        generation = self.generation
        last_block = None
        phone_silent = False
        while not self.closed:
            if resume is not None:
                with self.audio_lock:
                    revision, muted = self.mute_revision, self.controls.muted
                discard = resume.before_read(phone, revision, muted)
            # Tag a block when its first bytes arrive. A mute transition
            # during a split read must invalidate the entire block.
            block = phone.recv(1 if framed else len(SILENCE))
            if not block:
                return
            if framed and block == pcm_stream.RESUME and resume and resume.supports_marker:
                resume.acknowledge(read_exact(phone, 4))
                continue
            started = time.monotonic()
            current = self.generation
            if framed:
                # Timestamp and tag the header, before the blocking read of
                # its payload. Never join samples across a mute or a stall.
                header = block[0]
                try:
                    width, channels, size = pcm_stream.layout(header)
                except ValueError:
                    return
                payload = read_exact(phone, size)
            elif len(block) < len(SILENCE):
                block += read_exact(phone, len(SILENCE) - len(block))
            now = time.monotonic()
            # Clearing the output queues alone would leave speech in the
            # denoiser and echo delay lines. Never play a stale split frame.
            if now - started > Playback.MAX_GAP:
                filters.reset()
                last_block = None
                continue
            if current != self.generation:
                continue
            # A complete read can span an entire mute cycle even before
            # we see its first byte. This also applies to legacy clients.
            if resume is not None and (discard or (
                    revision != self.mute_revision and not self.controls.muted)):
                continue
            if framed:
                block = pcm_stream.decode(header, payload)
                self.stream_bits = width * 8
                self.stats.set_channels(1 if header & 15 == pcm_stream.MONO_FULL else channels)
            if generation != current or (last_block is not None and
                                         started - last_block > Playback.MAX_GAP):
                filters.reset()
                generation = current
            last_block = now
            # Flush only on an explicit pause. A quiet PCM16 block can
            # round to zero without any mute or device change.
            paused = bool(header & pcm_stream.RESET) if framed else block == SILENCE
            processed = (filters.process(block, reset_silence=paused) if framed
                         else filters.process(block))
            self.publish(processed, generation, flush=paused and not phone_silent)
            phone_silent = paused

    def publish(self, processed, generation, flush=False):
        with self.audio_lock:
            if self.closed or generation != self.generation:
                return
            if flush:
                self.clear_outputs()
            if self.controls.muted:
                processed = SILENCE
            self.playback.push(processed)
            for listener in tuple(self.listeners):
                try:
                    listener.put_nowait(processed)
                except queue.Full:
                    pass
            # A local flush increments the generation. The caller must only
            # adopt the value from this publish, never a later UI mute.
            return self.generation

    def stream_url(self):
        if not self.local:
            self.local = serve(WebServer(("127.0.0.1", 0), Web),
                               ipaddress.ip_network("127.0.0.1/32"), self)
        return f"http://127.0.0.1:{self.local.server_port}{self.wave_path}"

    def share_apk(self):
        self.cancel_discovery()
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
            self.stats.close()
            self.stream_bits = 32
            self.discovery = None
            phone = self.phone
            self.clear_outputs()
        if self.nearby:
            self.nearby.close()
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
