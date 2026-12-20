"""Deterministic link metrics and pinned loopback sessions. No audio devices."""
from contextlib import closing
import hashlib
import ipaddress
import queue
import socket
import ssl
import time
import unittest
from unittest.mock import patch

from audio import SILENCE
import link_stats
from link_stats import LinkStats
import opus_codec
from receiver import Receiver, read_exact
from test_usb_hardware import tone
from test_wireless import packet

EMPTY = (None, None, None)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.stats = LinkStats()
        self.now = self.enterContext(patch.object(link_stats, "perf_counter", return_value=0.0))

    def test_loss_before_repair_and_rolloff(self):
        s = self.stats
        for seq in (0, 7, 9):
            s.packet(seq, 0, 0)
        self.assertEqual(s.snapshot(), EMPTY)
        s.packet(12, 1, 0)
        self.assertEqual(s.snapshot()[2], 0)
        self.now.return_value = 1.0
        s.packet(14, 3, 1)
        s.packet(13, 2, 1)  # Too late.
        s.packet(14, 3, 1)  # Duplicate.
        self.assertAlmostEqual(s.snapshot()[2], 100/3)
        self.now.return_value = 1.8
        s.packet(15, 3, 1.8)  # Contiguous after an idle period.
        self.assertEqual(s.snapshot()[2], 25)
        self.now.return_value = 5.2
        s.packet(16, 3, 5.2)
        self.assertAlmostEqual(s.snapshot()[2], 25)
        self.now.return_value = 6.1
        s.packet(17, 3, 6.1)
        self.assertEqual(s.snapshot()[2], 0)
        self.now.return_value = 12
        self.assertEqual(s.snapshot(), EMPTY)
        s.packet(80, 1, 12)
        self.assertEqual(s.snapshot()[2], 0)

    def test_udp_outage_with_healthy_tls_then_resumption(self):
        s = self.stats
        s.packet(7, 1, 0)
        s._probe = (0, 2, 4.)
        self.now.return_value = .51
        self.assertEqual(s.snapshot(), (2, 4., None))
        s.packet(58, 0, .51)
        self.assertAlmostEqual(s.snapshot()[2], 100*50/52)
        s.restart_sequence()
        for seq in range(120, 721):
            self.now.return_value = .52 + (seq - 120) / 100
            s.packet(seq, 0, self.now.return_value)
        self.assertEqual(s.snapshot()[2], 0.)

    def test_long_dropout_ages_out_gradually(self):
        # 100 packets/s, with frames 1 through 199 missing. At 6.49 s
        # only positions 150 through 199 are inside the last five seconds.
        s = self.stats
        s.packet(0, 1, 0)
        for seq in range(200, 650):
            s.packet(seq, 3, seq / 100)
        self.now.return_value = 6.49
        self.assertAlmostEqual(s.snapshot()[2], 10.)
        for seq in range(650, 701):
            s.packet(seq, 3, seq / 100)
        self.now.return_value = 7.
        self.assertEqual(s.snapshot()[2], 0.)

    def test_key_change_and_large_gaps(self):
        s = self.stats
        s.packet(0, 1, 0)
        s.restart_sequence()
        s.packet(20, 0, 0)
        s.packet(21, 1, 0)
        self.assertEqual(s.snapshot()[2], 0)
        s.packet(2**62, 3, 0)
        self.assertTrue(99 <= s.snapshot()[2] <= 100)
        self.assertEqual(len(s._packets), 4)  # No allocation per missing sequence.
        s.close()
        self.assertEqual(s.snapshot(), EMPTY)

    def test_frame_hints_expire(self):
        self.stats.set_channels(1)
        self.assertEqual(self.stats.snapshot(), (1, None, None))
        self.now.return_value = link_stats.MAX_AGE
        self.assertEqual(self.stats.snapshot(), EMPTY)
        self.assertRaises(ValueError, self.stats.set_channels, 3)


class CompanionTests(unittest.TestCase):
    def setUp(self):
        self.app = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.0/8"), 0)
        self.addCleanup(self.app.close)
        self.frames = queue.Queue()
        self.app.listeners.add(self.frames)
        self.assertEqual(self.app.stats.snapshot(), EMPTY)

    def connect(self, login, source="127.0.0.1"):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # Pin this session's exact certificate.
        raw = socket.create_connection(("127.0.0.1", self.app.port), timeout=3, source_address=(source, 0))
        tls = self.enterContext(context.wrap_socket(raw))
        self.assertEqual(hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest(),
                         self.app.pair.split("|")[3])
        tls.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        tls.sendall(self.app.token.encode() + login)
        return tls

    def audio(self):
        phone = self.connect(b"\n")
        self.assertEqual(read_exact(phone, 1), b"F")
        self.key = read_exact(phone, 16)
        return phone

    def wait(self, check):
        end = time.perf_counter() + 2
        while not check() and time.perf_counter() < end:
            time.sleep(.005)
        self.assertTrue(check(), self.app.stats.snapshot())

    def request(self, companion):
        self.assertEqual(read_exact(companion, 1), b"Q")
        return read_exact(companion, 4)

    def test_companion_identity_and_reconnect(self):
        self.assertEqual(self.connect(b"L" + bytes(16)).recv(1), b"N")
        phone = self.audio()
        old = self.key
        self.assertEqual(self.connect(b"L" + old, "127.0.0.2").recv(1), b"N")
        companion = self.connect(b"L" + old)
        challenge = self.request(companion)
        self.assertEqual(self.connect(b"L" + old).recv(1), b"B")
        companion.sendall(b"L" + challenge[:2])
        companion.sendall(challenge[2:] + b"\x02")
        stats = self.app.stats
        self.wait(lambda: stats.snapshot()[0] == 2)
        channels, rtt, loss = stats.snapshot()
        self.assertTrue(0 < rtt < link_stats.REPLY_TIMEOUT*1000)
        self.assertIsNone(loss)
        stats.set_channels(1)
        self.assertEqual(stats.snapshot()[0], 1)
        phone.close()
        self.wait(lambda: not self.app.exclusive.locked())
        self.assertEqual(stats.snapshot(), EMPTY)
        self.assertEqual(companion.recv(1), b"")
        self.audio()
        self.assertIsNot(self.app.stats, stats)
        self.assertEqual(self.app.stats.snapshot(), EMPTY)
        self.assertEqual(self.connect(b"L" + old).recv(1), b"N")

    def test_wrong_challenge_and_channel_rejected(self):
        self.audio()
        for bad_id, status in ((True, 1), (False, 3)):
            companion = self.connect(b"L" + self.key)
            challenge = self.request(companion)
            if bad_id:
                challenge = bytes([challenge[0] ^ 1]) + challenge[1:]
            companion.sendall(b"L" + challenge + bytes([status]))
            self.assertEqual(companion.recv(1), b"")
            self.assertEqual(self.app.stats.snapshot(), EMPTY)

    @patch.object(link_stats, "INTERVAL", .05)
    @patch.object(link_stats, "REPLY_TIMEOUT", .15)
    def test_timeout_does_not_stop_audio_or_remote_noise(self):
        phone = self.audio()
        companion = self.connect(b"L" + self.key)
        first = self.request(companion)
        companion.sendall(b"L" + first + b"\0")
        second = self.request(companion)
        self.assertNotEqual(first, second)
        self.assertIsNotNone(self.app.stats.snapshot()[1])
        phone.sendall(SILENCE)
        self.assertEqual(self.frames.get(timeout=1), SILENCE)
        self.assertEqual(self.connect(b"?" + self.key).recv(1), b"0")
        companion.sendall(b"L" + second)  # Missing the status byte.
        self.assertEqual(companion.recv(1), b"")
        self.assertEqual(self.app.stats.snapshot(), EMPTY)
        self.request(self.connect(b"L" + self.key))
        phone.sendall(SILENCE)
        self.assertEqual(self.frames.get(timeout=1), SILENCE)

    @unittest.skipUnless(opus_codec.DLL.is_file(), "Build the optional Opus DLL for UDP loopback")
    def test_authenticated_udp_gaps_and_unmute(self):
        phone = self.connect(b"U")
        self.assertEqual(read_exact(phone, 1), b"U")
        control = read_exact(phone, 16)
        key = read_exact(phone, 32)
        udp = self.enterContext(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        udp.connect(("127.0.0.1", int.from_bytes(read_exact(phone, 2), "big")))
        self.assertEqual(self.connect(b"L" + control).recv(1), b"N")
        udp.send(packet(key, 3, 0))
        self.assertEqual(read_exact(phone, 1), b"A")
        self.assertEqual(self.frames.get(timeout=1), SILENCE)
        stats = self.app.stats
        self.assertEqual(stats.snapshot(), EMPTY)
        companion = self.connect(b"L" + control)
        companion.sendall(b"L" + self.request(companion) + b"\x01")
        with closing(opus_codec.Encoder()) as encoder:
            frame = encoder.encode(tone((1000, 1500), .1))
        udp.send(packet(key, 4, 1, frame))
        self.frames.get(timeout=1)
        udp.send(packet(bytes(32), 999, 0))  # Not authenticated.
        udp.send(packet(key, 6, 3, frame, frame))
        self.frames.get(timeout=1)  # Recovered copy.
        self.frames.get(timeout=1)
        self.wait(lambda: stats.snapshot()[0] == 1 and stats.snapshot()[2] == 100/3)
        self.app.set_muted(True)
        self.app.set_muted(False)
        udp.send(packet(key, 7, 0))
        self.assertEqual(read_exact(phone, 1), b"R")
        binding = read_exact(phone, 16)
        udp.send(packet(key, 30, 0, binding=binding))
        udp.send(packet(key, 31, 1, frame, binding=binding))
        self.frames.get(timeout=1)
        self.frames.get(timeout=1)
        self.wait(lambda: stats.snapshot()[2] == 20)
        phone.close()
        self.wait(lambda: self.app.peer is None)
        self.assertEqual(stats.snapshot(), EMPTY)


if __name__ == "__main__":
    unittest.main()
