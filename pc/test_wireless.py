"""Opus-over-UDP tests. Bind loopback only, with synthetic stereo samples."""
from contextlib import closing
import hashlib
import ipaddress
import queue
import socket
import ssl
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from audio import SILENCE
from opus_codec import Decoder, Encoder
from receiver import Receiver, read_exact
from test_usb_hardware import tone
from wireless import PacketReader


def packet(key, seq, mode, current=b"", previous=b"", binding=None):
    number = seq.to_bytes(8, "big")
    data = bytes([mode]) + current + previous
    return number + AESGCM(key).encrypt(b"AMU1" + number, data, binding)


class DatagramTests(unittest.TestCase):
    def test_bad_packet_does_not_change_position(self):
        key = bytes(32)
        reader = PacketReader(key)
        for data in (b"", bytes(345), bytes(1024), packet(key, 999, 4),
                     packet(key, 999, 2), packet(bytes([1])*32, 999, 0)):
            self.assertIsNone(reader.open(data))
        zero = packet(key, 1, 0)
        changed = bytearray(zero)
        changed[7] = 45
        self.assertIsNone(reader.open(bytes(changed)))
        self.assertEqual(reader.open(zero), (0, 1, b"", b""))
        self.assertIsNone(reader.open(zero))
        self.assertIsNone(reader.open(packet(key, 0, 0)))

    def setUp(self):
        self.app = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.0/8"), 0)
        self.tcp_port = self.app.port
        self.addCleanup(self.app.close)
        self.frames = queue.Queue()
        self.app.listeners.add(self.frames)
        self.udp = self.enterContext(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))

    def login(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # Compare against this receiver's pin below.
        raw = socket.create_connection(("127.0.0.1", self.tcp_port), timeout=3)
        tls = self.enterContext(context.wrap_socket(raw))
        fingerprint = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
        self.assertEqual(fingerprint, self.app.pair.split("|")[3])
        tls.sendall(self.app.token.encode() + b"U")
        self.assertEqual(read_exact(tls, 1), b"U")
        self.control = read_exact(tls, 16)
        self.key = read_exact(tls, 32)
        self.udp.connect(("127.0.0.1", int.from_bytes(read_exact(tls, 2), "big")))
        self.assertIsNone(self.app.peer)
        self.assertFalse(self.app.using_opus)
        self.send(0, 0)
        self.assertEqual(read_exact(tls, 1), b"A")
        self.assertEqual(self.read(), SILENCE)
        self.assertTrue(self.app.using_opus)
        return tls

    def send(self, *args):
        self.udp.send(packet(self.key, *args))

    def read(self):
        return self.frames.get(timeout=2)

    def wait_closed(self):
        end = time.monotonic() + 2
        while self.app.peer and time.monotonic() < end:
            time.sleep(.005)
        self.assertIsNone(self.app.peer)
        self.assertFalse(self.app.using_opus)

    def frames_for(self, n):
        with closing(Encoder()) as e:
            return [e.encode(tone((500 + 100*i, 1500), .25)) for i in range(n)]

    def test_drop_duplicate_reorder_and_recover_exact_encoded_sequence(self):
        self.login()
        frames = self.frames_for(9)
        with closing(Decoder()) as decoder:
            expected = [decoder.decode(data) for data in frames]
        self.send(1, 1, frames[0])
        self.assertEqual(self.read(), expected[0])
        # Drop frame 2, deliver frame 3 with the recovery copy, then send
        # duplicates and out-of-order datagrams. Each sample appears once.
        self.send(3, 3, frames[2], frames[1])
        self.send(2, 2, frames[1], frames[0])
        self.send(3, 3, frames[2], frames[1])
        self.assertEqual(self.read(), expected[1])
        self.assertEqual(self.read(), expected[2])
        for i in (5, 6, 8, 9):
            self.send(i, 3, frames[i - 1], frames[i - 2])
        self.assertEqual([self.read() for _ in range(6)], expected[3:])
        self.send(10, 0)
        self.assertEqual(self.read(), SILENCE)

    def test_recover_first_frame_after_phone_mute(self):
        self.login()
        a, b = self.frames_for(2)
        self.send(1, 1, a)
        self.read()
        self.send(2, 0)
        self.assertEqual(self.read(), SILENCE)
        # 3 (first frame of new speech) is missing, but 4 includes a copy.
        self.send(4, 2, b, a)
        with closing(Decoder()) as decoder:
            self.assertEqual(self.read(), decoder.decode(a))
            self.assertEqual(self.read(), decoder.decode(b))

    def test_silence_and_fresh_call(self):
        tls = self.login()
        old_key, old_control = self.key, self.control
        frame = self.frames_for(1)[0]
        self.send(1, 1, frame)
        first = self.read()
        self.assertNotEqual(first, SILENCE)
        self.send(2, 0)
        self.assertEqual(self.read(), SILENCE)
        self.send(3, 1, frame)
        self.assertEqual(self.read(), first)
        tls.close()
        self.wait_closed()
        self.login()
        self.assertNotEqual(self.key, old_key)
        self.assertEqual(self.app.remote_noise(b"1", old_control), b"N")
        self.udp.send(packet(old_key, 100, 1, frame))
        self.send(1, 0)
        self.assertEqual(self.read(), SILENCE)

    def test_local_mute_discards_recovery_audio_and_bounds_gaps(self):
        tls = self.login()
        a, b, c = self.frames_for(3)
        self.send(1, 1, a)
        self.assertNotEqual(self.read(), SILENCE)
        self.app.set_muted(True)
        self.send(2, 2, b, a)
        self.assertEqual(self.read(), SILENCE)
        self.app.set_muted(False)
        self.send(4, 3, c, b)
        self.assertEqual(read_exact(tls, 1), b"R")
        binding = read_exact(tls, 16)
        self.send(5, 3, c, b)  # Delayed old encoder output must be discarded.
        self.udp.send(packet(self.key, 6, 0, binding=binding))
        self.udp.send(packet(self.key, 7, 1, a, binding=binding))
        self.udp.send(packet(self.key, 10000000, 3, c, b, binding=binding))
        self.udp.send(packet(self.key, 10000001, 0, binding=binding))
        with closing(Decoder()) as decoder:
            first = decoder.decode(a)
            decoder.reset()
            expected = decoder.decode(c)
        self.assertEqual([self.read() for _ in range(4)], [SILENCE, first, expected, SILENCE])

    def test_quick_mute_with_two_lost_restart_packets(self):
        self.login()
        a, b, c = self.frames_for(3)
        self.send(1, 1, a)
        self.assertNotEqual(self.read(), SILENCE)
        old = self.app.generation
        self.send(4, 3, c, b)
        with closing(Decoder()) as decoder:
            self.assertEqual(self.read(), decoder.decode(c))
        self.assertGreater(self.app.generation, old)
        self.send(5, 0)
        self.assertEqual(self.read(), SILENCE)

    def test_lost_mute_and_both_reset_packets_do_not_repeat_speech(self):
        self.login()
        a, b, c = self.frames_for(3)
        self.send(1, 1, a)
        self.assertNotEqual(self.read(), SILENCE)
        # 2=muted, 3=first new frame, 4=second new frame all vanished.
        self.send(5, 3, c, b)
        self.send(6, 0)
        with closing(Decoder()) as decoder:
            self.assertEqual(self.read(), decoder.decode(c))
        self.assertEqual(self.read(), SILENCE)

    def test_udp_port_collision_negotiates_an_alternative(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as busy:
            busy.bind(("127.0.0.1", 0))
            # Simulate another service taking the preferred UDP port.
            self.app.port = busy.getsockname()[1]
            self.login()
            self.assertNotEqual(self.udp.getpeername()[1], self.app.port)

    def test_dead_udp_times_out_even_with_tls_open(self):
        with patch("wireless.TIMEOUT", .2):
            self.login()
            self.wait_closed()


if __name__ == "__main__":
    unittest.main()
