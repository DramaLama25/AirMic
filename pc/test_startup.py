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

    def test_work_area_and_scaling(self):
        # 1080p at 150%, with taskbar and title/borders already in pixels.
        frame = app.win.RECT(-6, -42, 6, 6)
        work = app.win.RECT(0, 0, 1920, 1008)
        self.assertEqual(app.launch_geometry(work, frame, 1.5), ("888x630+288+7", True))
        work.left, work.right = -1920, 0
        self.assertEqual(app.launch_geometry(work, frame, 1.5), ("888x630+-1632+7", True))
        for height in (681, 682, 900):
            work.bottom = 48 + round(height * 1.5)
            actual = app.launch_geometry(work, frame, 1.5)
            self.assertEqual(actual[1], height < 682)
            if height >= 682:
                self.assertEqual(actual[0], "888x682")

    def check_layout(self, height, scale):
        self.enterContext(patch.object(app.ui.ScalingTracker, "get_window_dpi_scaling", return_value=scale))
        with patch.object(app, "startup_layout", return_value=(f"888x{height}", height < 682)):
            window = self.open_receiver(True)
        window.engine.peer = "127.0.0.1"
        window.engine.using_opus = True
        window.engine.stream_bits = None
        self.assertEqual(window._get_window_scaling(), scale)

        def edge(widget):
            return int(widget.place_info()["y"])

        def ordered(parent_height, *widgets):
            bottom = 0
            for widget in widgets:
                self.assertGreaterEqual(edge(widget), bottom)
                bottom = edge(widget) + widget.winfo_reqheight()
            self.assertLessEqual(bottom, parent_height)

        with patch.object(window.engine.stats, "snapshot", return_value=(0, 1499.9, 100.0)):
            for lang in LANGUAGES:
                with self.subTest(height=height, lang=lang):
                    window.apply_language(lang)
                    window.update_idletasks()
                    self.assertFalse(window.winfo_ismapped())
                    route, link = window.output.master, window.rtt_value.master
                    ordered(round(height * scale), window.language, window.left, link)
                    ordered(round(height * scale), window.mute, route, window.filters,
                            window.format_label, window.echo_status)
                    ordered(window.left.winfo_reqheight(), window.tips, window.picture, window.network,
                            window.share, window.hint)
                    ordered(route.winfo_reqheight(), window.level, window.output, window.explain, window.sound)
                    ordered(window.filters.winfo_reqheight(), window.backend, window.speakers,
                            window.threshold, window.gain)
                    ordered(link.winfo_reqheight(), window.rtt_value)
                    ordered(link.winfo_reqheight(), window.loss_value)
                    for label in (window.rtt_value, window.loss_value, window.format_label):
                        self.assertLessEqual(label.winfo_reqwidth(), round(label.cget("width") * scale) + 1)
                    self.assertEqual(window.picture.cget("height"), 236)
                    self.assertIn("1499.9", window.rtt_value.cget("text"))
                    self.assertEqual(window.loss_value.cget("text"), "100.0%")
                    self.assertIn(window.t("live_checking"), window.format_label.cget("text"))

    def test_compact_layout(self):
        self.check_layout(630, 1.5)

    def test_standard_layout(self):
        self.check_layout(682, 1.0)

    def check_window_restore(self, height, scale):
        size = f"888x{height}"
        self.enterContext(patch.object(app.ui.ScalingTracker, "get_window_dpi_scaling", return_value=scale))
        with patch.object(app, "startup_layout", return_value=(size + "+75+45", height < 682)):
            window = self.open_receiver(True)
        window.update_idletasks()
        pixels = (int(888 * scale), int(height * scale))
        self.assertEqual(window.wm_minsize(), pixels)
        self.assertEqual(window.wm_maxsize(), pixels)
        # Exercise the actual Tk binding while keeping the test window hidden.
        with patch.object(window, "geometry", wraps=window.geometry) as geometry:
            window.event_generate("<Map>")
            window.update_idletasks()
            geometry.assert_not_called()
            with patch.object(window, "state", return_value="normal"):
                window.left.event_generate("<Map>")
                window.update_idletasks()
                geometry.assert_not_called()
                window.event_generate("<Map>")
                window.update_idletasks()
                geometry.assert_called_once_with(size)  # Keep the user's current position.
        self.assertFalse(window.winfo_ismapped())

    def test_restore_high_dpi(self):
        self.check_window_restore(682, 2.5)

    def test_restore_compact(self):
        self.check_window_restore(630, 1.5)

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
