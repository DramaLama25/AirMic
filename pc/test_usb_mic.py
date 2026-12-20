"""Exercise the USB bridge with a fake subprocess. No driver, network or audio devices."""
from collections import deque
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import usb_mic
import test_usb_hardware as hardware

VOICE = struct.pack("<ff", 2 ** -17, -(2 ** -19)) * 480


def fake_helper(mode, path):
    if mode == "fail":
        print("x" * 10000 + "attach failed", file=sys.stderr)
        return 2
    if mode == "wait":
        return 0 if not sys.stdin.buffer.read() else 1
    if mode == "bad":
        print("READY invalid", flush=True)
        return 1
    if mode == "legacy":
        print("READY 1", flush=True)
        return 0 if not sys.stdin.buffer.read() else 1
    if mode == "stall":
        print("READY 1 F32LE2/2", flush=True)
        time.sleep(15)  # Deliberately leave the pipe full until the supervisor intervenes.
        return 2
    with open(path, "wb", buffering=0) as output:
        print("READY 1 F32LE2/2", flush=True)
        while packet := sys.stdin.buffer.read(3841):
            if packet[:1] not in (b"F", b"R") or len(packet) != 3841:
                return 4
            output.write(packet)
            if mode == "crash":
                print("device gone", file=sys.stderr)
                return 3
    return 0


class UsbMicTests(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.capture = Path(self.folder) / "synthetic.pcm"
        self.present = self.enterContext(patch.object(usb_mic, "studio_present", return_value=True))
        self.wav = object()
        self.receiver = SimpleNamespace(controls=SimpleNamespace(muted=False),
                                        peer="test", started=1, closed=False,
                                        listeners={self.wav})

    def wait(self, condition, timeout=4):
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() >= end:
                self.fail("Timed out waiting for the fake USB helper")
            time.sleep(.005)

    def start(self, mode="normal"):
        def spawn(low_latency):
            self.assertFalse(low_latency)
            self.child = subprocess.Popen(
                [sys.executable, "-B", __file__, "--fake", mode, str(self.capture)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                bufsize=0, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return self.child

        self.enterContext(patch.object(usb_mic, "available", return_value=True))
        self.enterContext(patch.object(usb_mic, "_spawn", side_effect=spawn))
        bridge = usb_mic.UsbMic(self.receiver)
        self.addCleanup(self.wait, lambda: bridge.state in ("failed", "closed"), 8)
        self.addCleanup(bridge.close)
        return bridge

    def test_low_latency_must_be_explicit(self):
        with patch.object(usb_mic.subprocess, "Popen") as launch:
            usb_mic._spawn(False)
            self.assertEqual(launch.call_args.args[0], [str(usb_mic.HELPER)])
            usb_mic._spawn(True)
            self.assertEqual(launch.call_args.args[0], [str(usb_mic.HELPER), "--low-latency"])

    def test_driver_and_packaged_helper_required(self):
        root = Path(self.folder)
        helper = root / "airmic-usb.exe"
        client = root / "USBip" / "usbip.exe"
        paths = {"ProgramFiles": self.folder, "ProgramW6432": self.folder}
        with patch.dict(os.environ, paths), patch.object(usb_mic, "HELPER", helper):
            client.parent.mkdir()
            client.touch()
            self.assertFalse(usb_mic.available())
            helper.touch()
            self.assertTrue(usb_mic.available())
            client.unlink()
            with patch.object(usb_mic, "_spawn") as spawn:
                bridge = usb_mic.UsbMic(self.receiver)
                self.assertEqual(bridge.state, "missing")
                spawn.assert_not_called()
                self.assertEqual(self.receiver.listeners, {self.wav})

    def test_stereo_float_mute_disconnect_reconnect_and_eof(self):
        bridge = self.start()
        voice = VOICE
        silence = bytes(3840)
        self.assertEqual(usb_mic.SILENCE, silence)
        self.wait(lambda: bridge.state == "ready")
        self.assertIn(bridge, self.receiver.listeners)
        bridge.put_nowait(voice)
        self.wait(lambda: self.capture.read_bytes() == b"F" + voice)
        self.receiver.controls.muted = True
        bridge.silence()
        bridge.put_nowait(b"\x77" * 3840)
        self.wait(lambda: self.capture.read_bytes().endswith(b"R" + silence))
        self.receiver.controls.muted = False
        bridge.put_nowait(voice)
        self.wait(lambda: self.capture.read_bytes().endswith(voice))
        self.receiver.peer = None
        self.wait(lambda: self.capture.read_bytes().endswith(b"R" + silence))
        self.receiver.started = 2
        self.receiver.peer = "test"
        bridge.put_nowait(voice)
        self.wait(lambda: self.capture.read_bytes().endswith(voice))
        bridge.close()
        self.wait(lambda: bridge.state == "closed")
        self.assertEqual(self.child.returncode, 0)
        self.assertEqual(self.receiver.listeners, {self.wav})
        data = self.capture.read_bytes()
        self.assertNotIn(b"\x77", data)
        self.assertEqual(data.count(voice), 3)
        self.assertTrue(data.endswith(b"R" + silence))

    def test_malformed_block_cannot_shift_stereo_alignment(self):
        bridge = self.start()
        self.wait(lambda: bridge.state == "ready")
        for bad in (bytes(960), VOICE[:-4], VOICE + VOICE):
            bridge.put_nowait(bad)
        bridge.put_nowait(VOICE)
        self.wait(lambda: self.capture.read_bytes().endswith(VOICE))
        data = self.capture.read_bytes()
        self.assertEqual(len(data) % 3841, 0)
        self.assertEqual(data[-3841:], b"F" + VOICE)
        self.assertEqual(data[:-3841], (b"R" + usb_mic.SILENCE) * (len(data)//3841 - 1))

    def test_wait_for_recording_input_and_distinguish_silence_from_flush(self):
        self.present.return_value = False
        bridge = self.start()
        self.wait(lambda: self.present.called)
        self.assertEqual("starting", bridge.state)
        self.present.return_value = True
        self.wait(lambda: bridge.state == "ready")
        bridge.put_nowait(usb_mic.SILENCE)
        self.wait(lambda: self.capture.read_bytes() == b"F" + usb_mic.SILENCE)
        bridge.silence()
        self.wait(lambda: self.capture.read_bytes().endswith(b"R" + usb_mic.SILENCE))

    def test_no_windows_input(self):
        self.present.return_value = False
        with patch.object(usb_mic, "START_TIMEOUT", 1):
            bridge = self.start()
            self.wait(lambda: bridge.state == "failed")
        self.assertIn("recording input", bridge.error)
        self.assertEqual(self.child.returncode, 0)

    def test_float_helper_required_before_sending_samples(self):
        self.assertEqual(usb_mic.ready_port(b"READY 0 F32LE2/2\n"), 0)
        self.assertEqual(usb_mic.ready_port(b"READY 255 F32LE2/2\r\n"), 255)
        for hello in (b"READY 1 F32LE2\n", b"READY 256 F32LE2/2\n", b"READY 1 F32LE2/2", b"READY 1 F32LE1\n",
                      b"READY -1 F32LE2/2\n", b"READY 1\n"):
            self.assertIsNone(usb_mic.ready_port(hello))
        bridge = self.start("legacy")
        self.wait(lambda: bridge.state == "failed")
        self.assertIn("Float32", bridge.error)
        self.assertEqual(self.child.returncode, 0)

    def test_timeout_sends_eof_before_termination(self):
        with patch.object(usb_mic, "START_TIMEOUT", .15):
            bridge = self.start("wait")
            bridge.put_nowait(VOICE)
            self.wait(lambda: bridge.state == "failed")
        self.assertEqual(self.child.returncode, 0)
        self.assertIn("timed out", bridge.error.lower())
        self.assertEqual(self.receiver.listeners, {self.wav})

    def test_first_block_during_reconnect(self):
        # Force a switch exactly as the pump takes its next queued frame.
        # The receiver and the pipe writer are separate threads in the app.
        receiver = self.receiver
        voice = VOICE
        with patch.object(usb_mic, "available", return_value=False):
            bridge = usb_mic.UsbMic(receiver)

        class Reconnect(deque):
            def popleft(frames):
                if receiver.started == 1:
                    bridge.silence()
                    receiver.started = 2
                    bridge.put_nowait(voice)
                else:
                    bridge.close()
                return super().popleft()

        bridge._frames = Reconnect(maxlen=6)
        with self.capture.open("wb") as stream:
            child = SimpleNamespace(stdin=stream, stdout=BytesIO(b"READY 1 F32LE2/2\n"))
            bridge._pump(child, threading.Event())
        data = self.capture.read_bytes()
        self.assertTrue(data.startswith(b"R" + usb_mic.SILENCE + b"F" + voice))
        self.assertEqual(data.count(voice), 1)
        self.assertTrue(data.endswith(usb_mic.SILENCE))

    def test_stalled_writer_times_out_and_releases_device(self):
        with patch.object(usb_mic, "WRITE_TIMEOUT", .15), patch.object(usb_mic, "DETACH_TIMEOUT", .15):
            bridge = self.start("stall")
            self.wait(lambda: bridge.state == "ready")

            def feed():
                bridge.put_nowait(VOICE)
                return bridge.state == "failed"

            self.wait(feed)
        self.assertIn("timed out", bridge.error.lower())
        self.assertIsNotNone(self.child.returncode)
        self.assertEqual(self.receiver.listeners, {self.wav})

    def test_cancel_before_ready(self):
        bridge = self.start("wait")
        self.wait(lambda: hasattr(self, "child"))
        bridge.put_nowait(VOICE)
        bridge.close()
        self.assertEqual(self.receiver.listeners, {self.wav})
        self.wait(lambda: bridge.state == "closed")
        self.assertEqual(self.child.returncode, 0)

    def test_failure_retains_bounded_diagnostic(self):
        bridge = self.start("fail")
        self.wait(lambda: bridge.state == "failed")
        self.assertTrue(bridge.error.endswith("attach failed"))
        self.assertLessEqual(len(bridge.error), 2048)
        self.assertEqual(self.receiver.listeners, {self.wav})

    def test_invalid_handshake(self):
        bridge = self.start("bad")
        self.wait(lambda: bridge.state == "failed")
        self.assertIn("READY", bridge.error)
        self.assertEqual(self.receiver.listeners, {self.wav})

    def test_helper_exits_during_stream(self):
        bridge = self.start("crash")
        self.wait(lambda: bridge.state == "ready")
        bridge.put_nowait(VOICE)
        self.wait(lambda: bridge.state == "failed")
        self.assertIn("device gone", bridge.error)
        self.assertEqual(self.receiver.listeners, {self.wav})


class StereoValidationTests(unittest.TestCase):
    """Verify the manual test's analyzer using memory buffers only."""

    def test_measure_delay_uses_precise_clock_and_continuous_audio(self):
        client = SimpleNamespace(name="fixture", timed=None, exclusive=False)
        clock = [0.0]

        def advance(seconds):
            clock[0] += seconds

        def deliver(packet):
            self.assertNotEqual(packet, hardware.SILENCE)  # Would reset the real USB queue.
            client.timed.append((clock[0] + .01325, packet))

        with patch.object(hardware.time, "perf_counter", side_effect=lambda: clock[0]), \
                patch.object(hardware.time, "sleep", side_effect=advance), redirect_stdout(StringIO()):
            samples = hardware.measure_delay(SimpleNamespace(sendall=deliver), [client])["fixture"]
            self.assertEqual(len(samples), 8)
            for value in samples:
                self.assertAlmostEqual(value, 13.25)
            self.assertIsNone(client.timed)
            with self.assertRaises(OSError):
                hardware.measure_delay(SimpleNamespace(sendall=Mock(side_effect=OSError)), [client])
            self.assertIsNone(client.timed)

    def test_sub_pcm16_stereo_and_exact_native_bits(self):
        pair = (1000, 1500)
        reference = hardware.tone(pair, 2 ** -17)
        self.assertEqual(len(reference), 3840)
        with redirect_stdout(StringIO()):
            hardware.check_stereo(reference * 50, pair, reference, False, "shared")
            pcm = b"".join(struct.pack("<i", round(x * 2**31))
                           for x, in struct.iter_unpack("<f", reference))
            hardware.check_stereo(pcm * 50, pair, reference, True, "exact")
            for frequencies in (pair[::-1], (1000, 1000), (0, 0)):
                raw = hardware.tone(frequencies, 2 ** -17) * 50
                with self.assertRaises(RuntimeError):
                    hardware.check_stereo(raw, pair, reference, False, "wrong channels")
            changed = bytearray(pcm)
            changed[8] ^= 1  # Same spectral content, altered PCM32 LSB.
            with self.assertRaisesRegex(RuntimeError, "bits changed"):
                hardware.check_stereo(changed * 50, pair, reference, True, "rounded")

    def test_studio_endpoint_required(self):
        device = dict(index=2, max_input_channels=2, max_output_channels=0,
                      default_samplerate=48000, name="Line (2- AirMic Studio)")
        with (patch.object(hardware, "endpoints", return_value=[device]),
              patch.object(hardware, "studio_present", return_value=True), redirect_stdout(StringIO())):
            self.assertIs(hardware.wait_for_device(None, True, 1), device)
            for name in ("Line (2- AirMic)", "Line (AirMic Studio Other)", "Other"):
                device["name"] = name
                with self.assertRaisesRegex(RuntimeError, "Refusing"):
                    hardware.wait_for_device(None, True, 1)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fake"]:
        sys.exit(fake_helper(*sys.argv[2:]))
    unittest.main()
