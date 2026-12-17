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


if __name__ == "__main__":
    unittest.main()
