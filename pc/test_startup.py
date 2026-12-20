"""Check the real desktop switches on a hidden, loopback-only Studio window."""
import ipaddress
import unittest
from unittest.mock import patch

from PIL import Image

import app
from i18n import LANGUAGES


class StartupTests(unittest.TestCase):
    def open_receiver(self, model):
        local = ("127.0.0.1", ipaddress.ip_network("127.0.0.1/32"), 0)
        self.enterContext(patch.object(app, "networks", return_value={"Test": local}))
        self.enterContext(patch.object(app, "device_snapshot", return_value=None))
        self.enterContext(patch.object(app, "outputs", return_value={}))
        self.enterContext(patch.object(app.usb_mic, "available", return_value=False))
        self.enterContext(patch.object(app.deep_filter, "available", return_value=model))
        self.enterContext(patch.object(app.App, "start"))
        self.enterContext(patch.object(app.App, "iconbitmap"))
        self.enterContext(patch.object(app, "Image")).open.return_value = Image.new("RGB", (42, 42))
        window = app.App(nearby=False)
        window.withdraw()
        self.addCleanup(self.close_receiver, window)
        window.connect("Test")
        window.refresh()
        return window

    @staticmethod
    def close_receiver(window):
        # Each test owns a separate Tk root. Cancel its pending DPI and
        # appearance callbacks before the next test creates a fresh root.
        for task in window.tk.splitlist(window.tk.call("after", "info")):
            window.after_cancel(task)
        window.exit_app()

    def test_speech_defaults_and_manual_override(self):
        window = self.open_receiver(True)
        self.assertEqual(window.backend.get(), "DeepFilterNet")
        self.assertEqual({name for name, switch in window.switches.items() if switch.get()},
                         {"noise", "rumble"})
        controls = window.engine.controls
        self.assertTrue(controls.deep_filter and controls.noise and controls.rumble)
        self.assertFalse(controls.gate)
        self.assertIsNone(controls.echo)
        self.assertIsNone(window.usb)
        self.assertEqual(window.current, app.NONE)
        window.switches["noise"].toggle()
        self.assertFalse(controls.noise)
        self.assertTrue(controls.rumble)
        window.switches["rumble"].toggle()
        window.change_backend("RNNoise")
        window.connect("Test")
        self.assertIsNot(controls, window.engine.controls)
        controls = window.engine.controls
        self.assertFalse(controls.noise)
        self.assertFalse(controls.rumble)
        self.assertFalse(controls.deep_filter)

    def test_link_indicators(self):
        window = self.open_receiver(True)
        receiver = window.engine
        self.assertEqual(window.rtt_value.cget("text"), "—")
        self.assertEqual(window.loss_value.cget("text"), "—")
        receiver.peer = "127.0.0.1"
        receiver.stream_bits = None
        window.update_link()
        self.assertNotIn("Float32", window.format_label.cget("text"))
        self.assertNotIn(window.t("live_checking"), window.format_label.cget("text"))
        receiver.stats.set_channels(0)
        window.update_link()
        self.assertIn(window.t("live_checking"), window.format_label.cget("text"))
        receiver.stream_bits = 24
        with patch.object(receiver.stats, "snapshot", return_value=(1, 8.25, None)):
            for language in LANGUAGES:
                window.apply_language(language)
                self.assertIn(window.t("live_mono"), window.format_label.cget("text"))
                self.assertIn("PCM24", window.format_label.cget("text"))
                self.assertIn("8.2", window.rtt_value.cget("text"))
                self.assertIn("TCP", window.loss_value.cget("text"))
        receiver.using_opus = True
        with patch.object(receiver.stats, "snapshot", return_value=(2, None, 1.83)):
            window.update_link()
            self.assertIn(window.t("live_stereo"), window.format_label.cget("text"))
            self.assertIn("Opus", window.format_label.cget("text"))
            self.assertEqual(window.loss_value.cget("text"), "1.8%")
            self.assertEqual(window.rtt_value.cget("text"), "—")
        receiver.peer = None
        window.update_link()
        self.assertEqual(window.loss_value.cget("text"), "—")
        self.assertNotIn("Opus", window.format_label.cget("text"))

    def test_build_without_model_starts_with_rnnoise(self):
        window = self.open_receiver(False)
        controls = window.engine.controls
        self.assertEqual(window.backend.get(), "RNNoise")
        self.assertTrue(controls.noise and controls.rumble)
        self.assertFalse(controls.deep_filter)


if __name__ == "__main__":
    unittest.main()
