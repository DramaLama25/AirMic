"""Headless fault tests and optional end-to-end checks against a real worker."""
from array import array
import math
from pathlib import Path
import random
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import deep_filter
from audio import Controls, Filters, SAMPLES, SILENCE

BLOCK = array("f", [.25, -.1] * SAMPLES).tobytes()


class DenoiseTests(unittest.TestCase):
    def setUp(self):
        self.controls = Controls()
        self.controls.noise = self.controls.deep_filter = True
        self.filters = Filters(self.controls)
        self.addCleanup(self.filters.close)

    def test_missing_helper_uses_rnnoise_until_toggle(self):
        with patch("deep_filter.available", return_value=False) as probe:
            fallback = Filters(Controls())
            fallback.controls.noise = True
            self.addCleanup(fallback.close)
            for _ in range(10):
                self.assertEqual(self.filters.process(BLOCK), fallback.process(BLOCK))
            self.assertIn("missing", self.controls.deep_filter_error)
            self.assertFalse(self.controls.deep_filter_ready)
            self.assertEqual(probe.call_count, 1)
            self.controls.deep_filter = False
            self.filters.process(SILENCE)
            self.assertEqual(self.controls.deep_filter_error, "")
            self.controls.deep_filter = True
            self.filters.process(BLOCK)
            self.assertEqual(probe.call_count, 2)

    def _fault(self, script, message):
        child = subprocess.Popen([sys.executable, "-B", "-c", script],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(child.kill)
        with patch("deep_filter.available", return_value=True), \
                patch("deep_filter._spawn", return_value=child), \
                patch("deep_filter.START_TIMEOUT", .5):
            deadline = time.monotonic() + 3
            while not self.controls.deep_filter_error and time.monotonic() < deadline:
                self.assertEqual(len(self.filters.process(BLOCK)), len(BLOCK))
                time.sleep(.005)
            self.assertIn(message, self.controls.deep_filter_error)
            self.assertFalse(self.controls.deep_filter_ready)
            self.assertIsNone(self.filters.worker)
            child.wait(timeout=2)

    def test_sustained_processing_delay(self):
        worker = deep_filter.DeepFilter.__new__(deep_filter.DeepFilter)
        worker.reset()
        with patch.object(worker, "close") as close:
            for _ in range(50):
                for latency in (.022, .003, .003):
                    worker._check_speed(latency)
            self.assertEqual(worker._backlog, 0)
            close.assert_not_called()
            with self.assertRaisesRegex(OSError, "keep up"):
                for _ in range(18):
                    worker._check_speed(.015)
            close.assert_called_once()

    def test_bad_version(self):
        self._fault("print('READY MONO', flush=True)", "Invalid")

    def test_startup_timeout(self):
        self._fault("import time; time.sleep(20)", "startup")

    def test_frame_timeout(self):
        self._fault(f"import sys,time; sys.stdout.buffer.write({deep_filter.READY!r}); "
                    "sys.stdout.buffer.flush(); time.sleep(20)",
                    "timed out during processing")

    def test_short_reply(self):
        self._fault(f"import sys; sys.stdout.buffer.write({deep_filter.READY!r}); sys.stdout.buffer.flush(); "
                    "sys.stdin.buffer.read(3841); print('short')", "Incomplete")

    def test_bad_samples(self):
        self._fault(f"import struct,sys; sys.stdout.buffer.write({deep_filter.READY!r}); "
                    "sys.stdout.buffer.flush(); sys.stdin.buffer.read(3841); "
                    "sys.stdout.buffer.write(struct.pack('<f', float('nan')) * 960); sys.stdout.buffer.flush()",
                    "Invalid DeepFilterNet audio")

    def test_toggle_off_during_launch(self):
        child = subprocess.Popen([sys.executable, "-B", "-c", "import time; time.sleep(20)"],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(child.kill)
        with patch("deep_filter.available", return_value=True), patch("deep_filter._spawn", return_value=child):
            self.filters.process(BLOCK)
            self.controls.noise = False
            self.assertEqual(self.filters.process(SILENCE), SILENCE)
            self.assertIsNone(self.filters.worker)
            self.assertFalse(self.controls.deep_filter_error)
            child.wait(timeout=2)

    def _start_model(self):
        if not deep_filter.available():
            self.skipTest("Pass --helper with a built airmic-denoise.exe to exercise the model")
        deadline = time.monotonic() + deep_filter.START_TIMEOUT + 1
        while not self.controls.deep_filter_ready and time.monotonic() < deadline:
            self.filters.process(BLOCK)
            self.assertFalse(self.controls.deep_filter_error)
            time.sleep(.01)
        self.assertTrue(self.controls.deep_filter_ready)
        self.filters.reset()

    def test_real_model_tail_and_mute(self):
        self._start_model()

        def send(block):
            return self.filters.process(block, reset_silence=False)

        def tone(channel):
            return array("f", (.35 * math.sin(i*math.pi/24) if ch == channel else 0
                               for i in range(SAMPLES) for ch in range(2))).tobytes()

        left, right = tone(0), tone(1)
        quiet = array("f", [1e-6] * (2 * SAMPLES)).tobytes()
        for floor in (SILENCE, quiet):
            self.filters.reset()
            self.assertEqual(send(floor), SILENCE)
            for _ in range(3):
                send(left)
            # The last 30 ms of audio must arrive on schedule, even if
            # the input drops below the model's power cutoff abruptly.
            for _ in range(3):
                result = array("f", send(floor))
                self.assertGreater(sum(x*y for x, y in zip(result, array("f", left))), .5)
                self.assertFalse(any(result[1::2]))
            self.assertEqual([send(floor) for _ in range(8)], [SILENCE]*8)
            resumed = [send(right) for _ in range(6)]
            self.filters.reset()
            self.assertEqual(resumed, [send(right) for _ in range(6)])

        # A single quiet block between two short sounds stays in place.
        self.filters.reset()
        for block in (left, SILENCE, right):
            send(block)
        a, gap, b = [array("f", send(SILENCE)) for _ in range(3)]
        self.assertGreater(max(a[::2]), .01)
        self.assertLess(max(map(abs, gap)), 1e-6)
        self.assertGreater(max(b[1::2]), .01)

        # PC mute cancels a tail already in progress. No queued audio may
        # appear when the first unmuted frame is itself quiet.
        for _ in range(3):
            send(left)
        self.assertNotEqual(send(SILENCE), SILENCE)
        self.controls.muted = True
        self.assertEqual(send(left), SILENCE)
        self.controls.muted = False
        self.assertEqual([send(quiet) for _ in range(4)], [SILENCE]*4)
        self.assertFalse(self.controls.deep_filter_error)

    def test_real_model(self):
        self._start_model()
        rng = random.Random(44)
        noise = [array("f", (sample for _ in range(SAMPLES)
                             for sample in (rng.uniform(-.05, .05), 0))).tobytes() for _ in range(150)]
        actual = [self.filters.process(n) for n in noise]
        left = array("f", b"".join(actual[50:]))[::2]
        original = array("f", b"".join(noise[50:]))[::2]
        ratio = math.sqrt(sum(x*x for x in left) / sum(x*x for x in original))
        print("DeepFilterNet3 synthetic noise RMS ratio:", round(ratio, 4))
        self.assertGreater(ratio, 0)
        self.assertLess(ratio, .5)
        self.assertFalse(any(array("f", b"".join(actual))[1::2]))
        # Two hops of lookahead and one of overlap add 30 ms of latency.
        def correlation(hops):
            offset = hops * SAMPLES
            return sum(x*y for x, y in zip(original[:8000], left[offset:offset+8000]))

        self.assertEqual(max(range(10), key=correlation), 3)
        # A legacy silent packet or explicit phone reset drops the tail.
        self.assertEqual(self.filters.process(SILENCE), SILENCE)
        self.assertEqual([self.filters.process(n) for n in noise[:12]], actual[:12])
        # A different frequency in each channel catches swaps and downmixes.
        pair = array("f", (sample for i in range(SAMPLES)
                           for sample in (.12 * math.sin(i*math.pi/24), .17 * math.sin(i*math.pi/12))))
        self.filters.reset()
        for _ in range(50):
            output = array("f", self.filters.process(pair.tobytes()))
        for i in (0, 1):
            own = sum(x*y for x, y in zip(pair[i::2], output[i::2]))
            other = sum(x*y for x, y in zip(pair[1-i::2], output[i::2]))
            self.assertGreater(abs(own), max(.01, 4 * abs(other)))
        self.assertFalse(self.controls.deep_filter_error)
        self.controls.noise = False
        self.assertEqual(self.filters.process(BLOCK), BLOCK)
        self.assertFalse(self.controls.deep_filter_ready)
        self.assertIsNone(self.filters.worker)


if __name__ == "__main__":
    if "--helper" in sys.argv:
        index = sys.argv.index("--helper")
        deep_filter.HELPER = Path(sys.argv[index + 1]).resolve(strict=True)
        del sys.argv[index:index + 2]
    unittest.main()
