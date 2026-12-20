"""Framed PCM conversion and synthetic loopback tests. No audio devices."""
from array import array
import hashlib
import ipaddress
import queue
import socket
import ssl
import time
import threading
import unittest
from unittest.mock import Mock, patch

from audio import Filters, SILENCE
import pcm_stream
from receiver import Receiver, read_exact


def signal(width, channels):
    """Independent sample fixtures including signed extrema and single-bit steps."""
    count = 480 if channels == 1 else 960
    if width == 4:
        values = [-1., -2**-26, -0., 0., 2**-26, 1.] * (count // 6)
        payload = array("f", values).tobytes()
    else:
        scale = 1 << (width * 8 - 1)
        levels = [-scale, 1, -1, scale - 1, 0, -scale + 1] * (count // 6)
        payload = b"".join(v.to_bytes(width, "little", signed=True) for v in levels)
        values = [v / scale for v in levels]
    expected = values if channels != 1 else [v for v in values for _ in range(2)]
    return bytes([width << 4 | channels]) + payload, array("f", expected).tobytes()


class ConversionTests(unittest.TestCase):
    def test_sample_bits_and_channel_order(self):
        for width in (2, 3, 4):
            for channels in (0, 1, 2):
                with self.subTest(width=width, channels=channels):
                    wire, stereo = signal(width, channels)
                    self.assertEqual(pcm_stream.layout(wire[0]), (width, channels, len(wire) - 1))
                    self.assertEqual(pcm_stream.decode(wire[0], wire[1:]), stereo)
                    self.assertRaises(ValueError, pcm_stream.decode, wire[0], wire[1:-1])
                    self.assertRaises(ValueError, pcm_stream.decode, wire[0], wire)

    def test_reject_all_reserved_headers(self):
        valid = {0x20, 0x21, 0x22, 0x30, 0x31, 0x32, 0x40, 0x41, 0x42}
        for header in tuple(valid):
            valid.add(header | 0x80)
            self.assertEqual(pcm_stream.layout(header | 0x80)[2], 0)
            self.assertEqual(pcm_stream.decode(header | 0x80, b""), SILENCE)
        valid.update({0x25, 0x35, 0x45})
        for header in set(range(256)) - valid:
            self.assertRaises(ValueError, pcm_stream.layout, header)


class FramedTests(unittest.TestCase):
    def setUp(self):
        self.app = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.1/32"), 0)
        self.addCleanup(self.app.close)
        self.frames = queue.Queue()
        self.app.listeners.add(self.frames)
        self.assertEqual(self.app.stream_bits, 32)

    def connect(self, login=b"XAirMic PCM v1   "):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # Pin this exact loopback certificate.
        raw = socket.create_connection(("127.0.0.1", self.app.port), timeout=3)
        tls = self.enterContext(context.wrap_socket(raw))
        self.assertEqual(hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest(),
                         self.app.pair.split("|")[3])
        tls.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        tls.sendall(self.app.token.encode() + login[:4])
        tls.sendall(login[4:])
        return tls

    def login(self):
        phone = self.connect()
        self.assertEqual(read_exact(phone, 1), b"X")
        self.key = read_exact(phone, 16)
        return phone

    def wait_closed(self):
        end = time.perf_counter() + 2
        while self.app.exclusive.locked() and time.perf_counter() < end:
            time.sleep(.005)
        self.assertFalse(self.app.exclusive.locked())
        self.assertIsNone(self.app.peer)
        self.assertEqual(self.app.stream_bits, 32)
        self.assertEqual(self.app.stats.snapshot(), (None, None, None))

    def test_switching_and_fragmentation(self):
        self.assertEqual(self.connect(b"XAirMic PCM v3   ").recv(1), b"N")
        self.assertIsNone(self.app.peer)
        phone = self.login()
        self.assertEqual(self.connect(b"\n").recv(1), b"B")
        self.assertEqual(self.connect(b"?" + self.key).recv(1), b"0")
        for width, channels in ((2, 0), (3, 2), (4, 1), (2, 1), (4, 2), (3, 1)):
            frame, expected = signal(width, channels)
            phone.sendall(frame[:1])
            phone.sendall(frame[1:37])
            phone.sendall(frame[37:])
            self.assertEqual(self.frames.get(timeout=2), expected)
            self.assertEqual(self.app.stream_bits, width * 8)
            self.assertEqual(self.app.stats.snapshot(), (channels, None, None))
        a, first = signal(4, 2)
        b, second = signal(2, 1)
        phone.sendall(a+b)
        self.assertEqual(self.frames.get(timeout=2), first)
        self.assertEqual(self.frames.get(timeout=2), second)
        self.app.set_muted(True)
        phone.sendall(b)
        self.assertEqual(self.frames.get(timeout=2), SILENCE)
        phone.close()
        self.wait_closed()
        legacy = self.connect(b"\n")
        self.assertEqual(legacy.recv(1), b"F")
        self.assertNotEqual(read_exact(legacy, 16), self.key)

    def test_quantized_silence_does_not_flush_audio_but_mute_does(self):
        phone = self.login()
        self.assertIsNone(self.app.stream_bits)
        self.enterContext(patch.object(self.app.playback, "stream", Mock()))
        active, expected = signal(2, 2)
        phone.sendall(active * 3 + bytes([0x22]) + bytes(1920))
        for _ in range(3):
            self.assertEqual(self.frames.get(timeout=2), expected)
        self.assertEqual(self.frames.get(timeout=2), SILENCE)
        self.assertEqual(self.app.playback.pending, expected * 3 + SILENCE)
        phone.sendall(bytes([0xa2]))
        self.assertEqual(self.frames.get(timeout=2), SILENCE)
        self.assertEqual(self.app.playback.pending, SILENCE)
        phone.sendall(active)
        self.assertEqual(self.frames.get(timeout=2), expected)

    def test_unequal_quiet_samples_retain_last_confirmed_mono_label(self):
        phone = self.login()
        quiet = array("f", [.0001, -.0001] * 480).tobytes()
        phone.sendall(b"\x45" + quiet)
        self.assertEqual(self.frames.get(timeout=2), quiet)
        self.assertEqual(self.app.stats.snapshot()[0], 1)
        phone.sendall(b"\x42" + quiet)
        self.assertEqual(self.frames.get(timeout=2), quiet)
        self.assertEqual(self.app.stats.snapshot()[0], 2)

    def test_mute_drops_audio_backlogged_in_tls(self):
        for login in (b"X" + pcm_stream.LOGIN, b"X" + pcm_stream.LEGACY_LOGIN, b"\n"):
            with self.subTest(login=login):
                phone = self.connect(login)
                self.assertEqual(read_exact(phone, 1), b"F" if login == b"\n" else b"X")
                read_exact(phone, 16)
                entered, release = threading.Event(), threading.Event()
                process = Filters.process

                def stalled(filters, block, **kwargs):
                    entered.set()
                    if not release.wait(2):
                        raise RuntimeError("test timed out waiting for unmute")
                    return process(filters, block, **kwargs)

                def wire(sample):
                    return (b"" if login == b"\n" else b"\x42") + array("f", [sample]*960).tobytes()

                with patch.object(Filters, "process", stalled):
                    phone.sendall(wire(.125))
                    try:
                        self.assertTrue(entered.wait(2))
                        self.app.set_muted(True)
                        phone.sendall(wire(.25)*4)
                        self.app.set_muted(False)
                    finally:
                        release.set()
                    if login == b"X" + pcm_stream.LOGIN:
                        marker = read_exact(phone, 5)
                        self.assertEqual(marker[:1], b"R")
                        phone.sendall(wire(.25))  # Still in transit from the old recorder.
                        self.app.set_muted(True)
                        self.app.set_muted(False)
                        phone.sendall(marker)
                        updated = read_exact(phone, 5)
                        self.assertNotEqual(marker, updated)
                        phone.sendall(marker + wire(.25) + updated[:2])
                        phone.sendall(updated[2:])
                    else:
                        # Give the legacy reader time to drain its socket.
                        time.sleep(.1)
                    phone.sendall(wire(.5))
                    self.assertEqual(self.frames.get(timeout=2), array("f", [.5]*960).tobytes())
                    phone.close()
                    self.wait_closed()
                    self.assertTrue(self.frames.empty())

    def test_legacy_first_read_spanning_mute_cycle(self):
        for framed in (False, True):
            with self.subTest(framed=framed):
                stale, _ = signal(4, 2)
                fresh, expected = signal(4, 1)
                resume = pcm_stream.Resume(self.app.mute_revision, False)
                phone, filters = Mock(), Mock()
                phone.pending.return_value = 0
                filters.process.side_effect = lambda block, **kw: block

                def pieces():
                    self.app.set_muted(True)
                    self.app.set_muted(False)
                    if framed:
                        yield stale[:1]
                        yield stale[1:]
                        yield fresh[:1]
                        yield fresh[1:]
                    else:
                        yield stale[1:]
                        yield expected
                    yield b""

                phone.recv.side_effect = pieces()
                with patch("pcm_stream.select.select", return_value=([], [], [])):
                    self.app.receive_audio(phone, filters, framed, resume)
                self.assertEqual(self.frames.get_nowait(), expected)
                self.assertTrue(self.frames.empty())

    def test_bad_header_or_truncated_frame_releases_slot(self):
        phone = self.login()
        phone.sendall(b"\x33")
        self.assertEqual(phone.recv(1), b"")
        self.wait_closed()
        phone = self.login()
        phone.sendall(b"\x31" + bytes(1439))
        phone.close()
        self.wait_closed()
        self.assertTrue(self.frames.empty())

    def test_mute_during_payload_drops_entire_packet(self):
        stale, _ = signal(3, 1)
        fresh, expected = signal(2, 2)

        def pieces():
            yield stale[:1]
            self.app.set_muted(True)
            yield stale[1:20]
            self.app.set_muted(False)
            yield stale[20:]
            yield fresh[:1]
            yield fresh[1:]
            yield b""

        phone, filters = Mock(), Mock()
        phone.recv.side_effect = pieces()
        filters.process.side_effect = lambda block, **kw: block
        self.app.receive_audio(phone, filters, framed=True)
        filters.reset.assert_called_once_with()
        filters.process.assert_called_once_with(expected, reset_silence=False)
        self.assertEqual(self.frames.get_nowait(), expected)
        self.assertTrue(self.frames.empty())

    def test_delayed_payload_does_not_change_metrics(self):
        frame, expected = signal(3, 1)
        stale, _ = signal(2, 2)
        with patch("receiver.time") as clock:
            clock.monotonic.return_value = 0

            def pieces():
                yield frame[:1]
                yield frame[1:]
                yield stale[:1]
                clock.monotonic.return_value = 1
                yield stale[1:]
                yield b""

            phone, filters = Mock(), Mock()
            phone.recv.side_effect = pieces()
            filters.process.side_effect = lambda block, **kw: block
            self.app.receive_audio(phone, filters, framed=True)
        filters.process.assert_called_once_with(expected, reset_silence=False)
        filters.reset.assert_called_once_with()
        self.assertEqual(self.app.stats.snapshot(), (1, None, None))
        self.assertEqual(self.app.stream_bits, 24)


if __name__ == "__main__":
    unittest.main()
