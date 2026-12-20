"""Exercise playback queues and echo device selection with no live audio."""
from array import array
import unittest
from unittest.mock import patch

from audio import Playback, SAMPLES, SILENCE
from echo import DEFAULT, choose_reference


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("audio.time.monotonic", return_value=10.0))
        self.playback = Playback()
        self.playback.stream = True  # Simulate the output callback without a device.
        self.playback.channels = 1
        self.before = array("h", [8192] * SAMPLES).tobytes()
        self.after = array("h", [-8192] * SAMPLES).tobytes()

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
