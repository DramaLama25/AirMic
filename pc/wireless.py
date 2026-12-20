"""Optional encrypted Opus stream. Never listen before a pinned TLS login."""
from contextlib import closing
import errno
import secrets
import select
import socket
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from audio import SILENCE
from opus_codec import Decoder

# 64-bit sequence number, authenticated mode, up to two 160-byte Opus
# frames and a 128-bit tag. A zero payload never carries earlier speech.
SIZES = (25, 185, 345, 345)
TIMEOUT = 4.0


class PacketReader:
    def __init__(self, key):
        self.cipher = AESGCM(key)
        self.highest = -1
        self.binding = None

    def open(self, packet):
        if len(packet) not in SIZES:
            return None
        sequence = int.from_bytes(packet[:8], "big")
        if sequence <= self.highest:
            return None
        try:
            body = self.cipher.decrypt(b"AMU1" + packet[:8], packet[8:], self.binding)
        except InvalidTag:
            return None
        mode = body[0]
        if mode >= len(SIZES) or len(packet) != SIZES[mode]:
            return None
        missing = sequence - self.highest - 1
        self.highest = sequence
        return mode, missing, body[1:161], body[161:]


class Playout:
    """Recover one missing frame immediately, without a retransmit delay."""
    def __init__(self, app, filters, decoder):
        self.app, self.filters, self.decoder = app, filters, decoder
        self.generation = app.generation
        self.silent = True

    def reset(self):
        self.decoder.reset()
        self.filters.reset()

    def accept(self, message, generation):
        mode, missing, current, previous = message
        changed = generation != self.generation
        self.generation = generation
        if mode == 0 or self.app.controls.muted:
            if not self.silent or changed:
                self.decoder.reset()
            # Run normal filter housekeeping even during a long mute.
            published = self.app.publish(self.filters.process(SILENCE), generation, flush=not self.silent)
            if published is not None:
                self.generation = published
            self.silent = True
            return
        # Two lost packets can hide BOTH reset markers after a quick mute.
        # Avoid speech prediction across the gap. A visible restart marker
        # must also clear output queues if the silence datagram was lost.
        restart = missing >= 2 or mode == 1 or (mode == 2 and missing == 1)
        if restart and not self.silent:
            with self.app.audio_lock:
                if generation != self.app.generation:
                    return
                self.app.clear_outputs()
                generation = self.generation = self.app.generation
        if changed or restart or self.silent:
            self.reset()
        if missing == 1 and previous and not changed:
            self._publish(previous, generation)
        self._publish(current, generation)
        self.silent = False

    def _publish(self, encoded, generation):
        block = self.decoder.decode(encoded)
        self.app.publish(self.filters.process(block, reset_silence=False), generation)


def receive(app, phone, filters, peer):
    # Prefer the same port number as TLS. On Windows, UDP exclusions can
    # differ from TCP, especially with virtual adapters and dynamic ports.
    # Tell the phone the actual port over the pinned TLS connection.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, closing(Decoder()) as decoder:
        try:
            udp.bind((app.address, app.port))
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EADDRINUSE):
                raise
            udp.bind((app.address, 0))
        udp.setblocking(False)
        key = secrets.token_bytes(32)
        packets = PacketReader(key)
        stats = app.stats
        audio = Playout(app, filters, decoder)
        phone.sendall(b"U" + app.control_key + key + udp.getsockname()[1].to_bytes(2, "big"))
        last_valid = time.monotonic()
        heartbeat = None
        revision = app.mute_revision
        while not app.closed:
            now = time.monotonic()
            if now - last_valid >= TIMEOUT:
                return
            # This TLS connection carries no further requests. A pending
            # read signals a Stop, disconnect or unexpected client data.
            readable, _, _ = select.select([phone, udp], [], [], .25)
            if phone in readable or app.closed:
                return
            if udp not in readable:
                continue
            try:
                packet, addr = udp.recvfrom(1024)
            except BlockingIOError:
                continue
            except OSError as exc:
                if getattr(exc, "winerror", None) == 10040:
                    continue  # WSAEMSGSIZE, datagram already discarded.
                raise
            if addr[0] != peer:
                continue
            with app.audio_lock:
                generation = app.generation
                muted = app.controls.muted
                latest = app.mute_revision
            if heartbeat is not None and latest != revision and not muted:
                # Discard all in-flight datagrams and the encoder lookahead
                # from PC mute. Only a sender that read this TLS message can
                # authenticate the next block with the new associated data.
                revision = latest
                packets.binding = secrets.token_bytes(16)
                stats.restart_sequence()
                phone.sendall(b"R" + packets.binding)
            message = packets.open(packet)
            if message is None:
                continue
            arrived = time.perf_counter()
            now = time.monotonic()
            if heartbeat is None:
                if message[0] != 0:
                    return  # Authenticated silence probe must precede audio.
                # TLS alone does not establish that UDP can cross the LAN.
                with app.audio_lock:
                    if app.closed:
                        return
                    app.using_opus = True
                    app.started = now
                    app.discovery = None
                    app.peer = peer
                phone.sendall(b"A")
                heartbeat = now
            elif now - heartbeat >= 1:
                phone.sendall(b"K")
                heartbeat = now
            if now - last_valid > .120:
                # Treat as a discontinuity even when the sequence numbers
                # are contiguous after a long network interruption.
                message = (message[0], 2, message[2], b"")
            last_valid = now
            try:
                audio.accept(message, generation)
            except ValueError:
                # An authenticated but invalid Opus frame ends this call.
                return
            # Use the original authenticated sequence once per datagram.
            # A playout reset can synthesize a gap, and FEC can publish two
            # frames. Neither should alter the network loss measurement.
            stats.packet(packets.highest, message[0], arrived)
