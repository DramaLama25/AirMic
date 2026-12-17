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

from audio import Controls, Filters, Playback, SILENCE, SAMPLES, preferred_output
from receiver import Receiver
from echo import Echo, DEFAULT, choose_reference


def tone(hz, amplitude):
    return array("h", (round(amplitude * math.sin(i*2*math.pi*hz / 48000))
                      for i in range(SAMPLES))).tobytes()


class AudioTests(unittest.TestCase):
    def test_virtual_speaker_rejected(self):
        class FakeHost:
            def get_default_wasapi_loopback(self):
                return {"name": "Line 1 (Virtual Audio Cable) [Loopback]", "isLoopbackDevice": True}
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
            self.e.controls.muted = True
            sender.sendall(block*4)
            self.assertEqual(stream.read(10*960)[-960:], SILENCE)
        sender.close()
        for i in range(50):
            if self.e.peer is None:
                break
            time.sleep(.01)
        self.phone(self.e.token, b"Y")

    def test_apk(self):
        url = self.e.share_apk()
        with urllib.request.urlopen(url, timeout=3) as response:
            self.assertEqual(response.read(), Path(__file__).with_name("AirMic.apk").read_bytes())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(url.replace("AirMic.apk", "other.file"), timeout=2)
        self.e.stop_sharing()


if __name__ == "__main__":
    unittest.main(verbosity=2)
