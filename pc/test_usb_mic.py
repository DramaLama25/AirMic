"""Exercise the USB bridge with a fake subprocess. No driver, network or audio devices."""
from collections import deque
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import usb_mic


def fake_helper(mode, path):
    if mode == "fail":
        print("x" * 10000 + "attach failed", file=sys.stderr)
        return 2
    if mode == "wait":
        return 0 if not sys.stdin.buffer.read() else 1
    if mode == "bad":
        print("READY invalid", flush=True)
        return 1
    if mode == "stall":
        print("READY 1", flush=True)
        time.sleep(15)  # Deliberately leave the pipe full until the supervisor intervenes.
        return 2
    with open(path, "wb", buffering=0) as output:
        print("READY 1", flush=True)
        while data := sys.stdin.buffer.read(960):
            output.write(data)
            if mode == "crash":
                print("device gone", file=sys.stderr)
                return 3
    return 0


class UsbMicTests(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.capture = Path(self.folder) / "synthetic.pcm"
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
        def spawn():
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

    def test_pcm_mute_disconnect_reconnect_and_eof(self):
        bridge = self.start()
        voice = b"\x01\x02" * 480
        silence = bytes(960)
        self.wait(lambda: bridge.state == "ready")
        self.assertIn(bridge, self.receiver.listeners)
        bridge.put_nowait(voice)
        self.wait(lambda: self.capture.read_bytes() == voice)
        self.receiver.controls.muted = True
        bridge.silence()
        bridge.put_nowait(b"\x77" * 960)
        self.wait(lambda: self.capture.read_bytes().endswith(silence))
        self.receiver.controls.muted = False
        bridge.put_nowait(voice)
        self.wait(lambda: self.capture.read_bytes().endswith(voice))
        self.receiver.peer = None
        self.wait(lambda: self.capture.read_bytes().endswith(silence))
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
        self.assertTrue(data.endswith(silence))

    def test_timeout_sends_eof_before_termination(self):
        with patch.object(usb_mic, "START_TIMEOUT", .15):
            bridge = self.start("wait")
            bridge.put_nowait(b"\x42" * 960)
            self.wait(lambda: bridge.state == "failed")
        self.assertEqual(self.child.returncode, 0)
        self.assertIn("timed out", bridge.error.lower())
        self.assertEqual(self.receiver.listeners, {self.wav})

    def test_first_block_during_reconnect(self):
        # Force a switch exactly as the pump takes its next queued frame.
        # The receiver and the pipe writer are separate threads in the app.
        receiver = self.receiver
        voice = b"\x01\x02" * 480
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
            child = SimpleNamespace(stdin=stream, stdout=BytesIO(b"READY 1\n"))
            bridge._pump(child, threading.Event())
        data = self.capture.read_bytes()
        self.assertTrue(data.startswith(usb_mic.SILENCE + voice))
        self.assertEqual(data.count(voice), 1)
        self.assertTrue(data.endswith(usb_mic.SILENCE))

    def test_stalled_writer_times_out_and_releases_device(self):
        with patch.object(usb_mic, "WRITE_TIMEOUT", .15), patch.object(usb_mic, "DETACH_TIMEOUT", .15):
            bridge = self.start("stall")
            self.wait(lambda: bridge.state == "ready")

            def feed():
                bridge.put_nowait(b"\x02" * 960)
                return bridge.state == "failed"

            self.wait(feed)
        self.assertIn("timed out", bridge.error.lower())
        self.assertIsNotNone(self.child.returncode)
        self.assertEqual(self.receiver.listeners, {self.wav})

    def test_cancel_before_ready(self):
        bridge = self.start("wait")
        self.wait(lambda: hasattr(self, "child"))
        bridge.put_nowait(b"\x42" * 960)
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
        bridge.put_nowait(b"\x03" * 960)
        self.wait(lambda: bridge.state == "failed")
        self.assertIn("device gone", bridge.error)
        self.assertEqual(self.receiver.listeners, {self.wav})


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fake"]:
        sys.exit(fake_helper(*sys.argv[2:]))
    unittest.main()
