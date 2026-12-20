"""All tests stay on this PC. No microphone, speakers or drivers required."""
import audioop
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
from receiver import Receiver, WaveBuffer, WebServer
from echo import Echo, DEFAULT, choose_reference


def tone(hz, amplitude):
    return array("h", (round(amplitude * math.sin(i*2*math.pi*hz / 48000))
                      for i in range(SAMPLES))).tobytes()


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
        c.noise = c.rumble = False
        ref = Echo()
        self.addCleanup(ref.close)
        c.echo = ref
        ref.rate, ref.channels = 48000, 1
        rng = random.Random(290)
        far = [array("h", (rng.randrange(-4800,4800) for _ in range(SAMPLES))).tobytes()
               for _ in range(450)]
        result = []
        for i, block in enumerate(far):
            ref.feed(block)
            # A room echo delayed by 80 ms, plus a quieter second reflection.
            mic = audioop.add(audioop.mul(far[i-8], 2, .4), audioop.mul(far[i-10], 2, .1), 2) if i>=10 else SILENCE
            result.append(self.filters.process(mic))
        self.assertIsNone(ref.error)
        residual = audioop.rms(b"".join(result[-100:]), 2)
        print("Echo RMS before and after:", audioop.rms(mic, 2), residual)
        self.assertLess(residual, audioop.rms(mic, 2) * .2)
        # A local signal with no loudspeaker playback must still be audible.
        near = tone(550, 3500)
        for i in range(120):
            ref.feed(SILENCE)
            local = self.filters.process(near)
        self.assertGreater(audioop.rms(local, 2), 800)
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
        c.noise = c.rumble = False
        block = tone(1000, 12000)
        self.assertEqual(self.filters.process(block), block)
        c.gain = 12
        self.assertEqual(audioop.max(self.filters.process(block), 2), 32768)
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
        self.controls.noise = False
        for hz in (30, 1000):
            samples = array("h", (round(5000*math.sin(i*2*math.pi*hz/48000)) for i in range(48000)))
            chunks = [self.filters.process(samples[i:i+480].tobytes()) for i in range(0,len(samples),480)]
            ratio = audioop.rms(b"".join(chunks[50:]), 2) / audioop.rms(samples, 2)
            print("High-pass, Hz and RMS ratio:", hz, round(ratio, 3))
            if hz == 30:
                self.assertLess(ratio, .36)
            else:
                self.assertGreater(ratio, .96)

    def test_noise(self):
        rng = random.Random(12)
        self.controls.rumble = False
        signal = array("h", (rng.randrange(-1800, 1801) for _ in range(48000)))
        chunks = [self.filters.process(signal[i:i+480].tobytes()) for i in range(0,len(signal),480)]
        ratio = audioop.rms(b"".join(chunks[50:]), 2) / audioop.rms(signal, 2)
        print("RNNoise synthetic noise RMS ratio:", round(ratio, 3))
        self.assertLess(ratio, .5)
        self.assertEqual(self.filters.process(SILENCE), SILENCE)

    def test_playback(self):
        playback = Playback()
        playback.stream = True  # Feed the callback without opening a device.
        buf = bytearray(1920)
        block = tone(500, 3000)
        for _ in range(3):
            playback.push(block)
        playback.render(buf, 480, None, None)
        self.assertEqual(buf, audioop.tostereo(block, 2, 1, 1))
        for _ in range(1000):
            playback.push(block)
        self.assertLessEqual(len(playback.pending), len(buf) * 12)
        playback.clear()
        playback.render(buf, 480, None, None)
        self.assertEqual(buf, bytes(len(buf)))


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
        return phone

    def test_wav_and_auth(self):
        self.phone("0"*32, b"N")
        self.e.controls.noise = self.e.controls.rumble = False
        sender = self.phone(self.e.token, b"Y")
        self.phone(self.e.token, b"B")
        with urllib.request.urlopen(self.e.stream_url(), timeout=3) as stream:
            self.assertEqual(stream.read(44)[:4], b"RIFF")
            block = tone(1000, 8000)
            for i in range(10):
                sender.sendall(block[:43])
                sender.sendall(block[43:])
                time.sleep(.01)
            self.assertIn(block, stream.read(15*960))
            self.e.set_muted(True)
            sender.sendall(block*4)
            self.assertEqual(stream.read(10*960)[-960:], SILENCE)
        sender.close()
        for i in range(50):
            if self.e.peer is None:
                break
            time.sleep(.01)
        self.phone(self.e.token, b"Y")

    def test_partial_wav_reserve_is_discarded_on_reconnect(self):
        # Two blocks cannot start a WAV player. They must not be used to
        # prime the next session, even when both phones have the same IP.
        self.e.controls.noise = self.e.controls.rumble = False
        old, fresh = tone(300, 5000), tone(750, 9000)
        sender = self.phone(self.e.token, b"Y")
        with urllib.request.urlopen(self.e.stream_url(), timeout=3) as stream:
            stream.read(44 + len(SILENCE))
            sender.sendall(old * 2)
            sender.close()
            for _ in range(100):
                if self.e.peer is None:
                    break
                time.sleep(.005)
            self.assertIsNone(self.e.peer)
            other = self.phone(self.e.token, b"Y")
            other.sendall(fresh * 5)
            data = stream.read(20 * len(SILENCE))
            self.assertIn(fresh, data)
            self.assertNotIn(old, data)

    def test_filter_startup_failure_releases_phone_slot(self):
        with patch("receiver.Filters", side_effect=OSError("audio initialization failed")):
            self.phone(self.e.token, b"")
        self.phone(self.e.token, b"Y")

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
