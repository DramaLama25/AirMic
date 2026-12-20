"""Exercise stereo processing, playback queues and echo selection without devices."""
from array import array
import math
import unittest
from unittest.mock import patch

from audio import Controls, Filters, Playback, SAMPLES, SILENCE, outputs
from echo import DEFAULT, Echo, choose_reference


class StereoTests(unittest.TestCase):
    def setUp(self):
        self.controls = Controls()
        self.filters = Filters(self.controls)
        self.addCleanup(self.filters.close)

    def test_float_bypass_preserves_bits_and_distinct_channels(self):
        # Half of one PCM24 step on the left, and a one-ULP difference
        # from -0.5 on the right. Either integer conversion loses detail.
        original = array("f", [2**-24, -.5 - 2**-24] * SAMPLES).tobytes()
        self.assertEqual(len(original), 3840)
        self.assertEqual(self.filters.process(original), original)
        for invalid in (bytes(960), original[:-1], original * 2):
            with self.assertRaises(ValueError):
                self.filters.process(invalid)

    def test_nonfinite_data_cannot_poison_processing(self):
        reference = array("f", [.25, -.125] * SAMPLES)
        self.controls.rumble = True
        clean = self.filters.process(reference.tobytes())
        for bad in (math.inf, -math.inf, math.nan):
            invalid = reference[:]
            invalid[-1] = bad
            self.assertEqual(self.filters.process(invalid.tobytes()), SILENCE)
            self.assertEqual(self.filters.process(reference.tobytes()), clean)
        self.controls.rumble = False
        oversized = array("f", [1e30, -1.5] * SAMPLES).tobytes()
        self.assertEqual(self.filters.process(oversized), array("f", [1, -1] * SAMPLES).tobytes())

    def test_linked_gate_and_limiter_keep_balance(self):
        self.controls.gate = True
        original = array("f", [.5, -2**-20] * SAMPLES).tobytes()
        self.assertEqual(self.filters.process(original), original)
        self.controls.gain = 12
        expected = array("f", [1, -2**-19] * SAMPLES).tobytes()
        self.assertEqual(self.filters.process(original), expected)

    def test_low_cut_and_noise_do_not_bleed_into_silent_channel(self):
        self.controls.rumble = self.controls.noise = True
        signal = array("f", (sample for i in range(SAMPLES)
                             for sample in (.2 * math.sin(i * math.pi / 12), 0.0)))
        blocks = [array("f", self.filters.process(signal.tobytes())) for _ in range(10)]
        self.assertTrue(any(any(b[::2]) for b in blocks))
        self.assertFalse(any(any(b[1::2]) for b in blocks))
        self.controls.rumble = self.controls.noise = False
        self.assertEqual(self.filters.process(signal.tobytes()), signal.tobytes())

    def test_echo_history_cannot_replay_after_mute_or_reconnect(self):
        self.controls.echo = echo = Echo()
        self.addCleanup(echo.close)
        loud = array("f", (sample for i in range(SAMPLES)
                           for sample in (.4 * math.sin(i * math.pi / 12), 0.0))).tobytes()
        quiet = array("f", [2**-19, 0.0] * SAMPLES).tobytes()
        # AEC can delay microphone samples by a block. All three boundaries
        # must discard that audio even when the GUI has not closed loopback.
        for boundary in ("reset", "digital mute", "disconnect"):
            with self.subTest(boundary=boundary):
                for _ in range(20):
                    output = self.filters.process(loud)
                self.assertGreater(max(array("f", output)), .1)
                if boundary == "reset":
                    self.filters.reset()
                elif boundary == "digital mute":
                    self.assertEqual(self.filters.process(SILENCE), SILENCE)
                else:
                    self.filters.close()
                    self.filters = Filters(self.controls)
                    self.addCleanup(self.filters.close)
                resumed = array("f", self.filters.process(quiet))
                self.assertLess(max(map(abs, resumed)), .001)
                self.assertIsNone(echo.error)


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("audio.time.monotonic", return_value=10.0))
        self.playback = Playback()
        self.playback.stream = True  # Simulate the output callback without a device.
        self.before = array("f", [2**-24, -.25] * SAMPLES).tobytes()
        self.after = array("f", [.25, -.125] * SAMPLES).tobytes()

    def render(self):
        out = bytearray(len(SILENCE))
        self.playback.render(out, SAMPLES, None, None)
        return bytes(out)

    def test_short_jitter_preserves_reserve(self):
        self.playback.push(self.before)
        self.clock.return_value += .05
        self.playback.push(self.after)
        self.playback.push(self.after)
        self.assertEqual(self.render(), self.before)

    def test_shared_mode_monitor_uses_float_and_system_rate_conversion(self):
        self.playback.stream = None
        with patch("audio.sd.RawOutputStream") as stream, patch("audio.sd.WasapiSettings") as settings:
            self.playback.select({"index": 4, "default_samplerate": 44100, "max_output_channels": 2})
            settings.assert_called_once_with(auto_convert=True)
            self.assertEqual(stream.call_args.kwargs["samplerate"], 48000)
            self.assertEqual(stream.call_args.kwargs["channels"], 2)
            self.assertEqual(stream.call_args.kwargs["dtype"], "float32")
            for _ in range(3):
                self.playback.push(self.before)
            self.assertEqual(self.render(), self.before)
            self.playback.select(None)

    def test_mono_monitor_mix_does_not_change_source(self):
        self.playback.channels = 1
        for _ in range(3):
            self.playback.push(self.after)
        out = bytearray(SAMPLES * 4)
        self.playback.render(out, SAMPLES, None, None)
        self.assertEqual(out, array("f", [.0625] * SAMPLES).tobytes())
        self.assertEqual(self.playback.level, .25)

    def test_ambiguous_outputs_excluded_in_any_order(self):
        def device(index, name, host=0, channels=2):
            return dict(index=index, name=name, hostapi=host, max_output_channels=channels)

        phones = device(0, "Headphones")
        devices = [phones, device(1, "Speakers"), device(2, "Speakers"),
                   device(3, "Headphones", host=1), device(4, "Headphones", channels=0)]
        hosts = [{"name": "Windows WASAPI"}, {"name": "MME"}]
        with patch("audio.sd.query_hostapis", return_value=hosts), patch("audio.sd.query_devices") as scan:
            for entries in (devices, devices[::-1], devices + [device(5, "Speakers")]):
                scan.return_value = entries
                self.assertEqual(outputs(), {"Headphones": phones})

    def test_stalled_sender_cannot_replay_partial_reserve(self):
        for _ in range(2):
            self.playback.push(self.before)
        self.assertEqual(self.render(), SILENCE)
        self.clock.return_value += 2
        self.playback.push(self.after)
        self.assertEqual(self.render(), SILENCE)
        self.playback.push(self.after)
        self.playback.push(self.after)
        self.assertEqual(self.render(), self.after)

    def test_stalled_output_cannot_replay_old_queue(self):
        for _ in range(3):
            self.playback.push(self.before)
        self.clock.return_value += 2
        self.assertEqual(self.render(), SILENCE)

    def test_meter_expires_even_without_a_playback_stream(self):
        self.playback.stream = None
        self.playback.push(self.before)
        self.assertEqual(self.playback.level, .25)
        self.clock.return_value += 2
        self.assertEqual(self.playback.level, 0)
        self.playback.push(self.after)
        self.assertEqual(self.playback.level, .25)
        self.playback.clear()
        self.assertEqual(self.playback.level, 0)


class EchoReferenceTests(unittest.TestCase):
    class Host:
        def __init__(self, names):
            self.devices = [{"name": name + " [Loopback]", "isLoopbackDevice": True,
                             "index": i} for i, name in enumerate(names)]

        def get_default_wasapi_device(self, *, d_out):
            return {"name": "Speakers" if d_out else "Microphone"}

        def get_default_wasapi_loopback(self):
            # PyAudioWPatch uses the first substring match.
            return next(device for device in self.devices if "Speakers" in device["name"])

        def get_loopback_device_info_generator(self):
            yield from self.devices

    def test_default_speaker_requires_exact_match(self):
        host = self.Host(["Speakers HDMI", "Speakers"])
        self.assertEqual(choose_reference(host, DEFAULT)["index"], 1)

    def test_missing_or_ambiguous_loopback_is_rejected(self):
        for names in (["Speakers HDMI"], ["Speakers", "Speakers"]):
            for selection in (DEFAULT, "Speakers"):
                with self.subTest(names=names, selection=selection), self.assertRaises(ValueError):
                    choose_reference(self.Host(names), selection)


if __name__ == "__main__":
    unittest.main()
