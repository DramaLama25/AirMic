"""Check receiver controls without creating a window, audio stream or USB device."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from i18n import Labels

# app.py imports the native audio engine and sets a theme at import time.
# Only its menu and button callbacks are exercised here.
with patch.dict(sys.modules, {"audio": Mock(), "echo": Mock(), "receiver": Mock(),
                              "customtkinter": Mock(CTk=object)}):
    import app


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.ui = SimpleNamespace(t=Labels("en"), current=app.NONE, devices={app.NONE: None},
                                  usb=None, usb_available=False, explain=Mock(), sound=Mock())
        self.helper = Mock()
        self.helper.is_file.return_value = False
        self.enterContext(patch.object(app.usb_mic, "HELPER", self.helper))
        self.enterContext(patch.object(app, "cable", lambda name: name == "CABLE Input (VB-Audio)"))
        self.open_file = self.enterContext(patch.object(app.os, "startfile"))

    def check_labels(self, hint, button="sound", **params):
        app.App.output_labels(self.ui)
        self.ui.explain.configure.assert_called_with(text=self.ui.t(hint, **params))
        self.ui.sound.configure.assert_called_with(text=self.ui.t(button))

    def test_no_driver_installer(self):
        # A clean PC has no audio cable and no USB/IP client.
        self.check_labels("route_stream")
        app.App.open_sound(self.ui)
        self.open_file.assert_called_once_with("ms-settings:sound")
        for module in (app, sys.modules["translations"]):
            source = Path(module.__file__).read_text(encoding="utf-8").lower()
            for marker in ("muzychenko.net", "vac471lite.zip", "setup.exe", "runas"):
                self.assertNotIn(marker, source)

    def test_usb_is_opt_in(self):
        self.helper.is_file.return_value = True
        self.check_labels("usb_missing")
        self.ui.usb_available = True
        self.check_labels("route_usb")
        self.assertEqual(self.ui.current, app.NONE)
        self.ui.current = app.USB
        self.ui.usb = SimpleNamespace(state="ready")
        self.check_labels("usb_ready")
        self.open_file.assert_not_called()

    def test_usb_error_details(self):
        self.ui.current = app.USB
        self.ui.usb = SimpleNamespace(state="failed", error="Connection closed")
        self.check_labels("usb_failed", "usb_details")
        with patch.object(app.messagebox, "showwarning") as warn:
            app.App.open_sound(self.ui)
        warn.assert_called_once_with("AirMic", self.ui.t("usb_failed") + "\n\nConnection closed")
        self.open_file.assert_not_called()

    def test_monitor_and_existing_cable(self):
        self.ui.current = "Headphones"
        self.check_labels("route_monitor")
        self.ui.current = "CABLE Input (VB-Audio)"
        self.ui.devices[self.ui.current] = {}
        self.check_labels("route_mic", mic="CABLE Output")
        self.ui.current = app.NONE
        self.check_labels("route_only")

    def test_late_tethering_keeps_the_live_receiver(self):
        self.ui.engine = Mock()
        self.ui.network = Mock()
        self.ui.network.get.return_value = "Wi-Fi"
        self.ui.addresses = {"Wi-Fi": ("192.168.1.1", None)}
        choices = {**self.ui.addresses, "USB": ("192.168.42.2", None)}
        with patch.object(app, "networks", return_value=choices):
            app.App.refresh_networks(self.ui)
        self.ui.engine.close.assert_not_called()
        self.ui.network.configure.assert_called_once_with(values=["Wi-Fi", "USB"])
        self.ui.network.set.assert_called_once_with("Wi-Fi")
        self.assertIn("USB", self.ui.addresses)

    def test_backend_and_fallback_label(self):
        self.ui.engine = Mock()
        self.ui.backend = Mock()
        app.App.change_backend(self.ui, "DeepFilterNet")
        controls = self.ui.engine.controls
        self.assertTrue(controls.deep_filter)
        controls.noise, controls.deep_filter_error, controls.deep_filter_ready = True, "", False
        for expected, ready, error in (("DeepFilterNet… / RNNoise", False, ""),
                                       ("DeepFilterNet", True, ""),
                                       ("DeepFilterNet ! → RNNoise", False, "timeout")):
            controls.deep_filter_ready, controls.deep_filter_error = ready, error
            app.App.show_backend(self.ui)
            self.ui.backend.set.assert_called_with(expected)
        app.App.change_backend(self.ui, "RNNoise")
        self.assertFalse(controls.deep_filter)

    def test_dead_monitor_routes_to_stream_only(self):
        self.ui.refresh_networks = Mock()
        self.ui.engine = Mock()
        self.ui.engine.playback.active = False
        self.ui.current = "USB headphones"
        self.ui.output = Mock()
        self.ui.watch_devices = Mock()
        self.ui.select_device = Mock()
        self.ui.after = Mock()
        with patch.object(app, "device_snapshot", return_value=None), \
                patch.object(app.messagebox, "showwarning") as warn:
            app.App.watch_devices(self.ui)
        self.ui.select_device.assert_called_once_with(app.NONE)
        self.ui.output.set.assert_called_once_with(self.ui.t("none"))
        warn.assert_called_once()


if __name__ == "__main__":
    unittest.main()
