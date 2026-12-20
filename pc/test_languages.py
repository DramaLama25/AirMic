"""Desktop language checks without opening windows, devices or network sockets."""
import os
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

from i18n import (LANGUAGES, TEXT, Labels, match_language, preference,
                  preference_file, save_preference)


class LanguageTests(unittest.TestCase):
    def test_locale_mapping(self):
        examples = {"en-GB": "en", "zh-Hans-CN": "zh-CN", "hi-IN": "hi",
                    "es_MX": "es", "ar-EG": "ar", "fr-CA": "fr", "bn-BD": "bn",
                    "pt-PT": "pt-BR", "ru-RU": "ru", "ur-PK": "ur", "id-ID": "id"}
        self.assertEqual(list(examples.values()), list(LANGUAGES))
        for tag, expected in examples.items():
            self.assertEqual(match_language(tag), expected)
        self.assertEqual(match_language("de-DE"), "en")
        self.assertEqual(match_language(""), "en")

    def test_language_menu(self):
        with patch("i18n.windows_language", return_value="ru"):
            for selection in [None, *LANGUAGES]:
                t = Labels(selection)
                self.assertEqual(t.lang, selection or "ru")
                entries = t.menu_entries()
                self.assertEqual(entries[t.current_entry()], selection)
                self.assertEqual(set(entries.values()), {None, *LANGUAGES})

    def test_translations(self):
        def fields(value):
            return sorted(name for _, name, _, _ in Formatter().parse(value) if name is not None)

        for code, messages in TEXT.items():
            t = Labels(code)
            self.assertEqual(messages.keys(), TEXT["en"].keys())
            for key, value in messages.items():
                with self.subTest(language=code, key=key):
                    self.assertTrue(value.strip())
                    self.assertEqual(fields(value), fields(TEXT["en"][key]))
                    t(key, mic="Line 1 (Virtual Audio Cable)", time="4:59")
            self.assertIn("4:59", t("transfer", time="4:59"))
            self.assertIn("CABLE Output", t("route_mic", mic="CABLE Output"))
            self.assertIn("USBip", messages["usb_missing"])
            for key in ("usb_missing", "route_usb"):
                self.assertIn(messages["usb"], messages[key])
            self.assertIn("Line (AirMic Studio)", messages["usb_ready"])
            self.assertTrue({"setup", "installer", "after_install", "route_install"}.isdisjoint(messages))

    def test_saved_preference(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            self.assertIsNone(preference())
            for code in LANGUAGES:
                save_preference(code)
                self.assertEqual(preference(), code)
            for invalid in [b"unexpected", b"\xff"]:
                preference_file().write_bytes(invalid)
                self.assertIsNone(preference())
            save_preference(None)
            self.assertFalse(preference_file().exists())


if __name__ == "__main__":
    unittest.main()
