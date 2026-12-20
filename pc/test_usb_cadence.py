"""Exercise the live cadence check with a simulated clock and no microphone."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import sys
import unittest
from unittest.mock import MagicMock, patch

import test_usb_hardware as hardware


class CadenceTests(unittest.TestCase):
    def setUp(self):
        self.sd = MagicMock()
        self.device = dict(index=18, name="Line (2- AirMic Studio)", max_input_channels=2,
                           max_output_channels=0, default_samplerate=48000)
        self.enterContext(patch.object(hardware, "endpoints", return_value=[self.device]))
        self.enterContext(patch.object(hardware, "studio_present", return_value=True))
        self.clock = self.enterContext(patch.object(hardware, "time"))
        self.output = self.enterContext(redirect_stdout(StringIO()))

    def simulate(self, counts, elapsed=1, warning=False):
        # Ignore a short, noisy startup. A sentinel stands in for the audio
        # buffer so the test fails if the counter starts reading samples.
        counts = iter([480, *counts])
        self.clock.perf_counter.return_value = 0

        def advance(duration):
            warmup = duration == .5
            self.clock.perf_counter.return_value += duration if warmup else elapsed
            callback = self.sd.RawInputStream.call_args.kwargs["callback"]
            callback(object(), next(counts), None, warmup or warning)

        self.clock.sleep.side_effect = advance

    def test_existing_input_uses_its_rate_and_actual_elapsed_time(self):
        self.device["default_samplerate"] = 44100
        self.simulate([46305] * 2, elapsed=1.05)
        with (patch.dict(sys.modules, sounddevice=self.sd), patch.object(sys, "platform", "win32"),
              patch.object(sys, "argv", ["test", "--live-cadence", "2"]),
              patch.object(hardware, "attach") as attach):
            hardware.main()
            attach.assert_not_called()
        settings = self.sd.RawInputStream.call_args.kwargs
        self.assertEqual((settings["device"], settings["samplerate"]), (18, 44100))
        self.assertIn("PASS: 92610 stereo frames", self.output.getvalue())

    def test_minimized_slowdown_even_when_average_passes(self):
        counts = [48000] * 10 + [34080] + [48000] * 10
        self.simulate(counts)
        with self.assertRaisesRegex(RuntimeError, "Worst interval 71.0%"):
            hardware.live_cadence(self.sd, len(counts))
        self.sd.RawInputStream.return_value.__exit__.assert_called_once()

    def test_persistent_drift_and_capture_warning(self):
        self.simulate([45600] * 2)
        with self.assertRaisesRegex(RuntimeError, "95.0% of real time"):
            hardware.live_cadence(self.sd, 2)
        self.simulate([48000], warning=True)
        with self.assertRaisesRegex(RuntimeError, "callback warnings"):
            hardware.live_cadence(self.sd, 1)

    def test_never_fall_back_to_default_input(self):
        self.device["index"] = -1
        with self.assertRaisesRegex(RuntimeError, "implicit"):
            hardware.live_cadence(self.sd, 2)
        self.sd.RawInputStream.assert_not_called()

    def test_refuse_mixed_modes_before_opening_any_stream(self):
        with (patch.object(sys, "argv", ["test", "helper.exe", "--live-cadence", "5"]),
              redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error):
            hardware.main()
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
