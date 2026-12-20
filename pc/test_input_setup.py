"""Offline USBip setup tests. Every download and subprocess is a test double."""
import hashlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from urllib.request import Request

import input_setup as setup


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.run = self.enterContext(patch.object(setup.subprocess, "run"))
        self.open = self.enterContext(patch.object(setup, "build_opener")).return_value.open
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, ProgramW6432=str(self.temp)))
        self.supported = self.enterContext(patch.object(setup, "_supported", return_value=True))
        self.key = self.enterContext(patch.object(setup, "_key", return_value=False))
        self.service = self.enterContext(patch.object(setup.psutil, "win_service_get"))
        self.runtime = self.enterContext(patch.object(setup, "_needs_runtime", return_value=False))
        self.data = b"dummy bytes, never executed"
        self.enterContext(patch.object(setup, "SIZE", len(self.data)))
        self.enterContext(patch.object(setup, "SHA256", hashlib.sha256(self.data).hexdigest()))
        self.valid = Mock(returncode=0, stdout=setup.SIGNER.encode("ascii") + b"\r\n")

    def response(self, data, size=None):
        body = io.BytesIO(data)
        body.status = 200
        body.headers = {"Content-Length": str(size if size is not None else setup.SIZE)}
        self.open.return_value = body

    def test_existing_or_unsupported_never_downloads(self):
        self.assertTrue(setup.available())
        self.supported.return_value = False
        self.assertEqual(setup.status(), "unsupported")
        self.assertRaises(setup.SetupError, setup.install)
        self.supported.return_value = True
        self.key.side_effect = PermissionError()
        self.assertEqual(setup.status(), "partial")
        self.key.side_effect = lambda root, name, *view: name.endswith("usbip2_filter")
        self.assertRaises(setup.SetupError, setup.install)
        self.key.side_effect = lambda root, name, *view: False
        (self.temp / "USBip").mkdir()
        self.assertEqual(setup.status(), "partial")
        self.assertRaises(setup.SetupError, setup.install)
        self.open.assert_not_called()
        self.run.assert_not_called()

    def test_prevent_automatic_upgrade(self):
        for hive in (setup.winreg.HKEY_CURRENT_USER, setup.winreg.HKEY_LOCAL_MACHINE):
            for view in (setup.winreg.KEY_WOW64_32KEY, setup.winreg.KEY_WOW64_64KEY):
                self.key.side_effect = lambda root, key, flags=0: (
                    root == hive and key == setup._UNINSTALL and flags == view)
                self.assertEqual(setup.status(), "partial")
                self.assertRaises(setup.SetupError, setup.install)
        self.open.assert_not_called()

    def test_driver_service_and_files(self):
        root = self.temp / "USBip"
        root.mkdir()
        self.key.return_value = True
        self.service.return_value.status.return_value = "running"
        (root / "usbip.exe").touch()
        self.assertEqual(setup.status(), "partial")
        (root / "libusbip.dll").touch()
        (root / "resources.dll").touch()
        self.assertEqual(setup.status(), "present")
        self.assertFalse(setup.available())
        self.runtime.return_value = True
        self.assertEqual(setup.status(), "partial")
        self.runtime.return_value = False
        self.service.return_value.status.return_value = "stopped"
        self.assertEqual(setup.status(), "partial")
        self.assertRaises(setup.SetupError, setup.install)
        self.open.assert_not_called()

    def test_redirect_host_and_protocol(self):
        redirect = setup._ReleaseRedirect().redirect_request
        for dest in ("http://release-assets.githubusercontent.com/payload",
                     "https://release-assets.githubusercontent.com.example.org/",
                     "https://release-assets.githubusercontent.com@example.org/"):
            self.assertRaises(setup.SetupError, redirect, Request(setup.URL), None, 302, "", {}, dest)
        dest = "https://release-assets.githubusercontent.com/payload"
        self.assertEqual(redirect(Request(setup.URL), None, 302, "", {}, dest).full_url, dest)

    def test_truncated_oversized_and_tampered(self):
        for data, header in ((self.data, setup.SIZE+1), (self.data[:-1], None),
                             (self.data + b"X", None), (self.data[:-1] + b"X", None)):
            self.response(data, header)
            self.assertRaises(setup.SetupError, setup.install)
        self.run.assert_not_called()

    def test_bad_windows_signature_or_wrong_publisher(self):
        for result in (Mock(returncode=1, stdout=self.valid.stdout), Mock(returncode=0, stdout=b"another")):
            self.response(self.data)
            self.run.return_value = result
            with self.assertRaisesRegex(setup.SetupError, "signature"):
                setup.install()
            self.run.assert_called_once()
            self.assertIn("Get-AuthenticodeSignature", self.run.call_args.args[0][-1])
            self.run.reset_mock()

    def test_changed_during_verification(self):
        self.response(self.data)
        self.run.return_value = self.valid
        with patch.object(setup, "status", side_effect=["missing", "partial"]):
            self.assertRaises(setup.SetupError, setup.install)
        self.run.assert_called_once()

    def test_interactive_client_only_and_locked_until_exit(self):
        for needs_runtime, code in ((False, 0), (True, 3010)):
            self.runtime.return_value = needs_runtime
            self.response(self.data)
            paths = []

            def fake(command, **kwargs):
                path = Path(kwargs["env"]["AIRMIC_SETUP"])
                self.assertNotIn(str(path), command[-1])
                paths.append(path)
                self.assertEqual(path.read_bytes(), self.data)
                with self.assertRaises(PermissionError):
                    path.write_bytes(b"replacement")
                if len(paths) == 1:
                    self.assertIn("Get-AuthenticodeSignature", command[-1])
                    return self.valid
                self.assertEqual(len(paths), 2)
                for flag in ("/NORESTART'", "/NOCLOSEAPPLICATIONS", "/NORESTARTAPPLICATIONS",
                             "/COMPONENTS=main,client", "-WindowStyle Normal", "-Verb RunAs", "-Wait",
                             "/TASKS=vcredist" if needs_runtime else "/TASKS=!vcredist"):
                    self.assertIn(flag, command[-1])
                self.assertNotIn("SILENT", command[-1])
                self.assertRaises(setup.SetupError, setup.install)
                return Mock(returncode=code)

            self.run.side_effect = fake
            with patch.object(setup, "status", side_effect=["missing", "missing", "present"]):
                self.assertIsNone(setup.install())
            self.assertEqual(paths[0], paths[1])
            self.assertFalse(paths[0].parent.exists())

    def test_cancel_failed_or_incomplete_wizard(self):
        for code in (1223, 2, 5, 1, 0, 3010):
            self.response(self.data)
            self.run.side_effect = [self.valid, Mock(returncode=code)]
            expected = setup.Cancelled if code in (1223, 2, 5) else setup.SetupError
            # Even an exit code of zero is insufficient if no driver was installed.
            with self.assertRaises(expected):
                setup.install()
            self.assertFalse(Path(self.run.call_args.kwargs["env"]["AIRMIC_SETUP"]).parent.exists())

    def test_registered_drivers_waiting_for_restart(self):
        self.response(self.data)
        root = self.temp / "USBip"

        def fake(command, **kwargs):
            if "Get-AuthenticodeSignature" in command[-1]:
                return self.valid
            root.mkdir()
            for name in ("usbip.exe", "libusbip.dll", "resources.dll"):
                (root / name).touch()
            self.key.return_value = True
            self.service.return_value.status.return_value = "stopped"
            self.service.return_value.start_type.return_value = "manual"
            return Mock(returncode=3010)

        self.run.side_effect = fake
        self.assertIsNone(setup.install())
        self.assertEqual(setup.status(), "partial")
        self.assertEqual(setup.status(pending_restart=True), "restart")
        self.assertFalse(setup.available())
        self.service.return_value.start_type.return_value = "disabled"
        self.assertEqual(setup.status(pending_restart=True), "partial")
        self.service.return_value.start_type.return_value = "manual"
        (root / "libusbip.dll").unlink()
        self.assertEqual(setup.status(pending_restart=True), "partial")

    def test_stopped_drivers_need_explicit_restart_code(self):
        self.response(self.data)
        self.run.side_effect = [self.valid, Mock(returncode=0)]
        with patch.object(setup, "status", side_effect=["missing", "missing", "partial"]) as inspect:
            self.assertRaises(setup.SetupError, setup.install)
        inspect.assert_called_with(pending_restart=False)


if __name__ == "__main__":
    unittest.main()
