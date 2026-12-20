"""Synthetic Studio Opus checks. No audio devices or network required."""
from array import array
import math
import unittest
from unittest.mock import patch

import opus_codec as opus

SILENCE = bytes(3840)
TONES = array("f", (sample for i in range(480)
                   for sample in (.10 * math.sin(math.pi*i/24), .20 * math.sin(math.pi*i/12)))).tobytes()


def amplitude(channel, hz):
    # Project onto both phases. The codec adds a short algorithmic delay.
    phase = 2 * math.pi * hz / 48000
    return 2 * abs(sum(sample * complex(math.cos(phase*i), math.sin(phase*i))
                       for i, sample in enumerate(channel))) / len(channel)


class AvailabilityTests(unittest.TestCase):
    def test_missing_local_dll(self):
        with patch.object(opus, "DLL", opus.DLL.with_name("missing-airmic-opus.dll")):
            self.assertFalse(opus.available())
            self.assertRaises(OSError, opus.Decoder)
            self.assertRaises(OSError, opus.Encoder)


@unittest.skipUnless(opus.DLL.is_file(), "Build the optional Windows Opus DLL to exercise the codec")
class CodecTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(opus.available())
        self.encoder = opus.Encoder()
        self.addCleanup(self.encoder.close)
        self.decoder = opus.Decoder()
        self.addCleanup(self.decoder.close)

    def test_stereo_and_bitrate(self):
        for pcm in [SILENCE]*5 + [TONES]*20:
            packet = self.encoder.encode(pcm)
            self.assertEqual(len(packet), 160)
            decoded = self.decoder.decode(packet)
            self.assertEqual(len(decoded), 3840)
        data = array("f", decoded)
        self.assertAlmostEqual(amplitude(data[::2], 1000), .10, delta=.015)
        self.assertAlmostEqual(amplitude(data[1::2], 2000), .20, delta=.025)
        self.assertLess(amplitude(data[::2], 2000), .01)
        self.assertLess(amplitude(data[1::2], 1000), .01)

    def test_loss_then_reset(self):
        self.assertEqual(self.decoder.decode(None), SILENCE)
        packets = [self.encoder.encode(TONES) for _ in range(12)]
        decoded = [self.decoder.decode(packet) for packet in packets]
        concealed = self.decoder.decode(None)
        self.assertEqual(len(concealed), len(SILENCE))
        self.assertGreater(max(array("f", concealed)), .05)
        # Mute must discard concealment history as well as ordinary audio.
        self.decoder.reset()
        self.assertEqual(self.decoder.decode(None), SILENCE)
        self.assertEqual(decoded, [self.decoder.decode(packet) for packet in packets])
        self.encoder.reset()
        self.assertEqual(packets, [self.encoder.encode(TONES) for _ in packets])

    def test_invalid_packet(self):
        # The last case declares two 5 ms frames but lacks required padding.
        for invalid in (b"", b"x"*501, b"\xff", b"\xfc", b"\xef\xc2"):
            with self.subTest(packet=invalid[:4]):
                self.assertRaises(ValueError, self.decoder.decode, invalid)
        self.assertEqual(len(self.decoder.decode(self.encoder.encode(TONES))), 3840)

    def test_invalid_pcm(self):
        self.assertRaises(ValueError, self.encoder.encode, SILENCE[4:])
        self.assertRaises(ValueError, self.encoder.encode, SILENCE * 2)
        for sample in (float("nan"), float("inf"), -1.01):
            block = array("f", [sample]).tobytes() + SILENCE[4:]
            self.assertRaises(ValueError, self.encoder.encode, block)

    def test_closed_codec(self):
        self.encoder.close()
        self.decoder.close()
        self.assertRaises(ValueError, self.encoder.encode, TONES)
        self.assertRaises(ValueError, self.decoder.decode, None)
        self.assertRaises(ValueError, self.encoder.reset)
        self.assertRaises(ValueError, self.decoder.reset)


if __name__ == "__main__":
    unittest.main()
