"""Check both QR layouts and view transitions without opening a display or microphone."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import app
from i18n import Labels
from qr_view import enlarge, qr_image


class QrTests(unittest.TestCase):
    def test_scannable_integer_grid_and_quiet_zone(self):
        for text in ("AirMic2|192.168.10.1|48765|" + "f" * 64 + "|" + "c" * 32,
                     "http://192.168.10.1:48766/test-fixture/AirMic.apk"):
            source = qr_image(text)
            n = source.width
            self.assertEqual(source.size, (n, n))
            for limit in (300, 619, 894, 1440, 2048):
                size = limit // n * n
                image = enlarge(source, limit)
                self.assertEqual(image.size, (size, size))
                self.assertEqual(len(image.getcolors()), 2)
                self.assertEqual(image.resize(source.size, Image.Resampling.NEAREST).tobytes(),
                                 source.tobytes())
                b = 4 * (size // n)
                for rect in ((0, 0, size, b), (0, 0, b, size), (0, size-b, size, size),
                             (size-b, 0, size, size)):
                    self.assertEqual(image.crop(rect).getextrema(), ((255, 255),) * 3)

    def test_fullscreen_does_not_create_new_invitation(self):
        view = SimpleNamespace(engine=SimpleNamespace(apk_deadline=410, peer=None), sharing=True,
                               full_qr=None, qr_source=object(), t=Labels("en"),
                               request=None, invite=None, show_pair=Mock())
        view.close_full_qr = lambda: app.App.close_full_qr(view)
        view.qr_title = lambda now: app.App.qr_title(view, now)
        with patch.object(app, "FullQr") as popup, patch.object(app.time, "monotonic", return_value=200) as clock:
            app.App.toggle_full_qr(view)
            self.assertIs(popup.call_args.args[1], view.qr_source)
            self.assertIn("3:30", popup.call_args.args[2])
            app.App.toggle_full_qr(view)
            popup.return_value.destroy.assert_called_once()
            self.assertIsNone(view.full_qr)
            self.assertEqual(view.engine.apk_deadline, 410)
            clock.return_value = 410
            app.App.toggle_full_qr(view)
            view.show_pair.assert_called_once()
            popup.assert_called_once()

    def test_close_pairing_on_new_session_even_at_same_ip(self):
        phone = SimpleNamespace(peer="192.168.10.2", started=40)
        view = SimpleNamespace(full_qr=object(), qr_session=40, sharing=False,
                               engine=phone, close_full_qr=Mock())
        app.App.check_qr_session(view)
        phone.peer = None
        app.App.check_qr_session(view)
        phone.peer = "192.168.10.2"
        phone.started = 45
        view.sharing = True
        app.App.check_qr_session(view)
        view.close_full_qr.assert_not_called()
        view.sharing = False
        app.App.check_qr_session(view)
        view.close_full_qr.assert_called_once()

    def test_never_show_qr_over_pin_or_approval(self):
        with patch.object(app, "FullQr") as popup:
            for request, invite in ((object(), None), (None, object())):
                view = SimpleNamespace(full_qr=None, engine=object(), qr_source=object(),
                                       request=request, invite=invite)
                app.App.toggle_full_qr(view)
            popup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
