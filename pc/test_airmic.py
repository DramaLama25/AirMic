"""All tests stay on this PC. No microphone, speakers or drivers required."""
from array import array
import hashlib
import ipaddress
import math
from pathlib import Path
import random
import socket
import ssl
import time
import unittest
import urllib.request
from unittest.mock import Mock, patch

from audio import Controls, Filters, Playback, SILENCE, SAMPLES, preferred_output
from receiver import Invitation, Receiver, WaveBuffer, WebServer, read_exact
from echo import Echo, DEFAULT, REFERENCE_SILENCE, choose_reference


def tone(hz, amplitude):
    """Stereo 10 ms Float32 tone, with amplitude specified in PCM16 units."""
    angle = 2 * math.pi * hz / 48000
    scale = amplitude / 32768
    return array("f", (sample for i in range(SAMPLES)
                       for sample in (scale * math.sin(i * angle),
                                      scale * .5 * math.sin(i * angle * 2)))).tobytes()


def rms(samples):
    return math.sqrt(sum(x * x for x in samples) / len(samples))


class AudioTests(unittest.TestCase):
    def test_virtual_speaker_rejected(self):
        class FakeHost:
            def get_default_wasapi_device(self, *, d_out):
                return {"name": "Line 1 (Virtual Audio Cable)"}

            def get_loopback_device_info_generator(self):
                yield {"name": "Line 1 (Virtual Audio Cable) [Loopback]", "isLoopbackDevice": True}
        with self.assertRaises(ValueError):
            choose_reference(FakeHost(), DEFAULT)

    def test_echo_resampling(self):
        ref = Echo()
        self.addCleanup(ref.close)
        ref.rate, ref.channels = 44100, 2
        stereo = array("h", [100, 300] * 441).tobytes()
        for _ in range(12):
            ref.feed(stereo)
        self.assertEqual(len(ref.frames), 8)
        self.assertEqual(ref.frames[-1], array("h", [200] * 480).tobytes())

    def test_echo_cancellation(self):
        c = self.controls
        ref = Echo()
        self.addCleanup(ref.close)
        c.echo = ref
        ref.rate, ref.channels = 48000, 1
        rng = random.Random(290)
        far = [array("h", (rng.randrange(-4800, 4800) for _ in range(SAMPLES)))
               for _ in range(450)]
        result = array("f")
        for i, block in enumerate(far):
            ref.feed(block.tobytes())
            # Different room echoes on each channel, delayed by 80 and 100 ms.
            mic = SILENCE
            if i >= 10:
                mic = array("f", (sample / 32768 for a, b in zip(far[i-8], far[i-10])
                                  for sample in (.4*a + .1*b, .1*a + .3*b))).tobytes()
            result.frombytes(self.filters.process(mic))
        self.assertIsNone(ref.error)
        for channel in (0, 1):
            residual = rms(result[-100 * 2 * SAMPLES + channel::2])
            before = rms(array("f", mic)[channel::2])
            print("Echo RMS ratio, channel", channel, round(residual / before, 3))
            self.assertLess(residual, before * .2)
        # A left-only local signal must stay on the left.
        near = array("f", tone(550, 3500))
        near[1::2] = array("f", [0.0] * SAMPLES)
        near = near.tobytes()
        for _ in range(120):
            ref.feed(REFERENCE_SILENCE)
            local = self.filters.process(near)
        self.assertGreater(rms(array("f", local)[::2]), 800 / 32768)
        self.assertLess(rms(array("f", local)[1::2]), 8 / 32768)
        self.assertEqual(self.filters.process(SILENCE), SILENCE)
        c.echo = None
        self.assertEqual(self.filters.process(near), near)

    def test_driver_arrival(self):
        names = ["Headphones", "HISENSE"]
        self.assertIsNone(preferred_output(names, None, True))
        names.append("Line 1 (Virtual Audio Cable)")
        self.assertEqual(preferred_output(names, None, True), names[-1])
        self.assertIsNone(preferred_output(names, None, False))
        self.assertEqual(preferred_output(names, "Headphones", True), "Headphones")
        self.assertIsNone(preferred_output(names, "Disconnected device", True))

    def setUp(self):
        self.controls = Controls()
        self.filters = Filters(self.controls)
        self.addCleanup(self.filters.close)

    def test_silence_gate_and_gain(self):
        c = self.controls
        block = tone(1000, 12000)
        self.assertEqual(self.filters.process(block), block)
        c.gain = 12
        self.assertEqual(max(array("f", self.filters.process(block))), 1.0)
        c.muted = True
        self.assertEqual(self.filters.process(block), SILENCE)
        c.muted = False
        c.gain = 0
        c.gate = True
        self.assertEqual(self.filters.process(tone(1000, 20)), SILENCE)
        self.assertEqual(self.filters.process(block), block)
        for _ in range(80):
            last = self.filters.process(tone(1000, 20))
        self.assertEqual(last, SILENCE)

    def test_low_cut(self):
        self.controls.rumble = True
        samples = array("f", (0.25 * math.sin(i*2*math.pi*hz/48000)
                              for i in range(48000) for hz in (30, 1000)))
        chunks = [self.filters.process(samples[i:i+960].tobytes()) for i in range(0, len(samples), 960)]
        result = array("f", b"".join(chunks[50:]))
        for i, hz in enumerate((30, 1000)):
            ratio = rms(result[i::2]) / rms(samples[i::2])
            print("High-pass, Hz and RMS ratio:", hz, round(ratio, 3))
            if hz == 30:
                self.assertLess(ratio, .36)
            else:
                self.assertGreater(ratio, .96)

    def test_noise(self):
        rng = random.Random(12)
        self.controls.noise = True
        signal = array("f", (rng.uniform(-.055, .055) for _ in range(96000)))
        chunks = [self.filters.process(signal[i:i+960].tobytes()) for i in range(0, len(signal), 960)]
        result = array("f", b"".join(chunks[50:]))
        for i in (0, 1):
            ratio = rms(result[i::2]) / rms(signal[i::2])
            print("RNNoise RMS ratio, channel", i, round(ratio, 3))
            self.assertLess(ratio, .5)
            self.assertGreater(ratio, 0)
        self.assertEqual(self.filters.process(SILENCE), SILENCE)

    def test_playback(self):
        playback = Playback()
        playback.stream = True  # Feed the callback without opening a device.
        buf = bytearray(len(SILENCE))
        block = tone(500, 3000)
        for _ in range(3):
            playback.push(block)
        playback.render(buf, 480, None, None)
        self.assertEqual(buf, block)
        for _ in range(1000):
            playback.push(block)
        self.assertLessEqual(len(playback.pending), len(buf) * 12)
        playback.clear()
        playback.render(buf, 480, None, None)
        self.assertEqual(buf, bytes(len(buf)))

    def test_unplugged_output_is_closed_even_if_abort_fails(self):
        playback = Playback()
        stream = Mock()
        stream.abort.side_effect = OSError("Unplugged")
        stream.active = False
        playback.stream = stream
        self.assertFalse(playback.active)
        playback.select(None)
        stream.close.assert_called_once()
        self.assertIsNone(playback.stream)


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.e = Receiver("127.0.0.1", ipaddress.ip_network("127.0.0.0/8"), 0)
        self.addCleanup(self.e.close)

    def phone(self, token, expected):
        ip, port, pin = self.e.pair.split("|")[1:4]
        sock = socket.create_connection((ip, int(port)), timeout=3)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        phone = ctx.wrap_socket(sock)
        self.addCleanup(phone.close)
        self.assertEqual(pin, hashlib.sha256(phone.getpeercert(binary_form=True)).hexdigest())
        phone.sendall((token+"\n").encode())
        self.assertEqual(phone.recv(1), expected)
        if expected == b"F":
            self.control_key = read_exact(phone, 16)
        return phone

    def test_only_live_phone_controls_noise(self):
        sender = self.phone(self.e.token, b"F")
        key = self.control_key
        self.assertEqual(self.e.remote_noise(b"?", key), b"0")
        self.assertEqual(self.e.remote_noise(b"1", key), b"1")
        self.assertTrue(self.e.controls.noise)
        self.assertEqual(self.e.remote_noise(b"0", bytes(16)), b"N")
        self.assertEqual(self.e.remote_noise(b"!", key), b"N")
        sender.close()
        for _ in range(100):
            if self.e.peer is None:
                break
            time.sleep(.005)
        self.phone(self.e.token, b"F")
        self.assertEqual(self.e.remote_noise(b"0", key), b"N")
        self.assertEqual(self.e.remote_noise(b"0", self.control_key), b"0")

    def test_discovery_is_opt_in_one_time_and_bounded(self):
        self.assertIsNone(self.e.discovery)
        with patch.object(self.e, "_announce"):
            invite = self.e.discover()
        self.assertEqual(invite.payload, self.e.pair.rsplit("|", 1)[0].encode())
        self.assertNotIn(self.e.token.encode(), invite.payload)
        pin = invite.pin.encode().ljust(32)
        self.assertEqual(self.e.redeem(pin), b"P" + self.e.token.encode())
        self.assertEqual(self.e.redeem(pin), b"N")
        for reason in ("timeout", "attempts", "cancel"):
            self.e.discovery = offer = Invitation(self.e.pair)
            if reason == "timeout":
                offer.deadline = time.monotonic() - 1
            elif reason == "attempts":
                for _ in range(5):
                    self.assertEqual(self.e.redeem(b"x" * 32), b"N")
            else:
                self.e.cancel_discovery()
            self.assertEqual(self.e.redeem(offer.pin.encode().ljust(32)), b"N")

    def test_wav_and_auth(self):
        self.phone("0"*32, b"N")
        self.e.controls.noise = self.e.controls.rumble = False
        sender = self.phone(self.e.token, b"F")
        self.phone(self.e.token, b"B")
        with urllib.request.urlopen(self.e.stream_url(), timeout=3) as stream:
            header = stream.read(58)
            self.assertEqual(header[:4], b"RIFF")
            self.assertEqual(header[8:16], b"WAVEfmt ")
            import struct
            self.assertEqual(struct.unpack_from("<IHHIIHHH", header, 16),
                             (18, 3, 2, 48000, 384000, 8, 32, 0))
            self.assertEqual(header[38:42], b"fact")
            self.assertEqual(header[50:54], b"data")
            block = tone(1000, 8000)
            for i in range(10):
                sender.sendall(block[:43])
                sender.sendall(block[43:])
                time.sleep(.01)
            self.assertIn(block, stream.read(15 * len(SILENCE)))
            self.e.set_muted(True)
            sender.sendall(block*4)
            self.assertEqual(stream.read(10 * len(SILENCE))[-len(SILENCE):], SILENCE)
        sender.close()
        for i in range(50):
            if self.e.peer is None:
                break
            time.sleep(.01)
        self.phone(self.e.token, b"F")

    def test_partial_wav_reserve_is_discarded_on_reconnect(self):
        # Two blocks cannot start a WAV player. They must not be used to
        # prime the next session, even when both phones have the same IP.
        self.e.controls.noise = self.e.controls.rumble = False
        old, fresh = tone(300, 5000), tone(750, 9000)
        sender = self.phone(self.e.token, b"F")
        with urllib.request.urlopen(self.e.stream_url(), timeout=3) as stream:
            stream.read(58 + len(SILENCE))
            sender.sendall(old * 2)
            sender.close()
            for _ in range(100):
                if self.e.peer is None:
                    break
                time.sleep(.005)
            self.assertIsNone(self.e.peer)
            other = self.phone(self.e.token, b"F")
            other.sendall(fresh * 5)
            data = stream.read(20 * len(SILENCE))
            self.assertIn(fresh, data)
            self.assertNotIn(old, data)

    def test_filter_startup_failure_releases_phone_slot(self):
        with patch("receiver.Filters", side_effect=OSError("audio initialization failed")):
            self.phone(self.e.token, b"")
        self.phone(self.e.token, b"F")

    def test_short_mute_flushes_queued_and_inflight_blocks(self):
        wave = WaveBuffer()
        self.e.listeners.add(wave)
        old, fresh = tone(300, 5000), tone(750, 9000)
        generation = self.e.generation
        for _ in range(2):
            self.e.publish(old, generation)
        self.e.set_muted(True)
        self.e.set_muted(False)
        # A filter invocation started before mute can finish after unmute.
        self.e.publish(old, generation)
        for _ in range(3):
            self.e.publish(fresh, self.e.generation)
        self.assertEqual(wave.read(), fresh)

    def test_split_frame_cannot_cross_a_mute_transition(self):
        old, fresh = tone(300, 5000), tone(750, 9000)

        def chunks():
            yield old[:17]
            self.e.set_muted(True)
            self.e.set_muted(False)
            yield old[17:]
            yield fresh
            yield b""

        phone, filters = Mock(), Mock()
        phone.recv.side_effect = chunks()
        filters.process.side_effect = lambda block: block
        self.e.receive_audio(phone, filters)
        filters.reset.assert_called_once_with()
        filters.process.assert_called_once_with(fresh)

    def test_idle_socket_flushes_filter_history_and_stale_partial_frame(self):
        old, fresh = tone(300, 5000), tone(750, 9000)
        phone, filters = Mock(), Mock()
        with patch("receiver.time.monotonic", return_value=0) as clock:
            def blocks():
                yield old
                clock.return_value = .5
                yield fresh
                yield old[:81]
                clock.return_value = 1.0
                yield old[81:]
                yield fresh
                yield b""

            phone.recv.side_effect = blocks()
            filters.process.side_effect = lambda block: block
            self.e.receive_audio(phone, filters)
        self.assertEqual(filters.reset.call_count, 2)
        self.assertEqual([call.args[0] for call in filters.process.call_args_list], [old, fresh, fresh])

    def test_wav_stall_and_overflow_keep_only_recent_audio(self):
        wave = WaveBuffer()
        old, fresh = tone(300, 5000), tone(750, 9000)
        with patch("receiver.time.monotonic", return_value=0) as clock:
            for _ in range(2):
                wave.put_nowait(old)
            clock.return_value = .5
            wave.put_nowait(fresh)
            self.assertEqual(wave.read(), SILENCE)
            for _ in range(10):
                wave.put_nowait(old)
            for _ in range(10):
                wave.put_nowait(fresh)
            self.assertEqual([wave.read() for _ in range(10)], [fresh] * 10)
            self.assertEqual(wave.read(), SILENCE)

    def test_apk_expires_even_if_ui_is_busy(self):
        url = self.e.share_apk()
        self.e.apk_deadline = time.monotonic() - 1
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(url, timeout=2)
        self.assertEqual(error.exception.code, 404)

    def test_apk(self):
        # A dynamically allocated phone port doesn't reserve its neighbor.
        with patch("receiver.WebServer", wraps=WebServer) as server:
            url = self.e.share_apk()
        self.assertEqual(server.call_args.args[0], ("127.0.0.1", 0))
        with urllib.request.urlopen(url, timeout=3) as response:
            self.assertEqual(response.read(), Path(__file__).with_name("AirMic.apk").read_bytes())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(url.replace("AirMic.apk", "other.file"), timeout=2)
        self.e.stop_sharing()


if __name__ == "__main__":
    unittest.main(verbosity=2)
