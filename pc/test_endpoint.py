"""Simulate WinMM enumeration. Never open a microphone or attach a USB device."""
import ctypes
import sys
import unittest
from unittest.mock import patch

import endpoint


class FakeWinMM:
    def __init__(self):
        self.devices = []

    def waveInGetNumDevs(self):
        return len(self.devices)

    def waveInGetDevCapsW(self, index, pointer, size):
        if size != ctypes.sizeof(endpoint._WaveInCaps):
            raise AssertionError("Wrong WAVEINCAPSW size")
        entry = self.devices[index]
        if entry is None:
            return 2  # MMSYSERR_BADDEVICEID
        caps = ctypes.cast(pointer, ctypes.POINTER(endpoint._WaveInCaps)).contents
        caps.szPname, caps.wChannels = entry
        return 0

    def waveInMessage(self, index, message, destination, size):
        key = ctypes.create_unicode_buffer(f"input-{index}")
        if message == 0x812:
            ctypes.cast(destination, ctypes.POINTER(ctypes.c_size_t)).contents.value = ctypes.sizeof(key)
        elif message == 0x811 and size == ctypes.sizeof(key):
            ctypes.memmove(destination, key, size)
        else:
            raise AssertionError("Unexpected device query")
        return 0


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeWinMM()
        self.enterContext(patch.object(endpoint, "_winmm", return_value=self.api))
        self.full_name = self.enterContext(patch.object(endpoint, "_friendly_name", return_value=""))

    @unittest.skipUnless(sys.platform == "win32", "Windows WCHAR layout")
    def test_waveincapsw_layout(self):
        self.assertEqual(ctypes.sizeof(endpoint._WaveInCaps), 80)
        self.assertEqual(endpoint._WaveInCaps.szPname.offset, 8)
        self.assertEqual(endpoint._WaveInCaps.wChannels.offset, 76)

    def test_attach_and_detach(self):
        self.assertFalse(endpoint.studio_present())
        self.api.devices = [("Line (AirMic)", 2), None, ("Line (2- AirMic Studio)", 2)]
        self.assertTrue(endpoint.studio_present())
        self.api.devices.pop()
        self.assertFalse(endpoint.studio_present())

    def test_localized_line_and_product_names(self):
        for name in ("AirMic Studio", "Line (AirMic Studio)", "Ligne (3- AirMic Studio)",
                     "Линейный вход (AirMic Studio)", "线路输入（2- AirMic Studio）"):
            with self.subTest(name=name):
                self.api.devices = [(name, 2)]
                self.assertTrue(endpoint.studio_present())
        self.full_name.assert_not_called()

    def test_truncated_product_needs_matching_full_name_on_the_same_input(self):
        for full in ("Линейный вход (2- AirMic Studio)", "Entrada de línea (2- AirMic Studio)"):
            with self.subTest(full=full):
                self.api.devices = [("Headset", 2), (full[:31], 2)]
                self.full_name.return_value = full
                self.assertTrue(endpoint.studio_present())
                self.full_name.assert_called_with("input-1")
                self.full_name.return_value = full[:-1] + " Pro)"
                self.assertFalse(endpoint.studio_present())
                self.full_name.return_value = "Line (2- AirMic Studio)"
                self.assertFalse(endpoint.studio_present())

    def test_truncated_name_while_endpoint_disappears(self):
        self.api.devices = [("Entrada de línea (2- AirMic Studio)"[:31], 2)]
        with patch.object(self.api, "waveInMessage", return_value=2):
            self.assertFalse(endpoint.studio_present())
            self.full_name.assert_not_called()
        self.full_name.side_effect = FileNotFoundError
        self.assertFalse(endpoint.studio_present())
        self.full_name.assert_called_once_with("input-0")

    def test_rejects_similar_or_incomplete_products(self):
        for name in ("Line (2- AirMic)", "Line (AirMic Studio Pro)", "AirMic Studio Monitor",
                     "Line (XAirMic Studio)", "Line (AirMic Studio", "AirMic Studio)"):
            with self.subTest(name=name):
                self.api.devices = [(name, 2)]
                self.assertFalse(endpoint.studio_present())

    def test_requires_one_stereo_input(self):
        for count in (0, 1, 4):
            self.api.devices = [("Line (AirMic Studio)", count)]
            self.assertFalse(endpoint.studio_present())
        self.api.devices = [("Line (AirMic Studio)", 2), ("Line (2- AirMic Studio)", 2)]
        self.assertFalse(endpoint.studio_present())

    def test_unavailable_driver(self):
        with patch.object(self.api, "waveInGetNumDevs", side_effect=OSError):
            self.assertFalse(endpoint.studio_present())


if __name__ == "__main__":
    unittest.main()
