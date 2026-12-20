"""Windows language detection and UI translations. Audio identifiers never get translated."""
import ctypes
import os
from pathlib import Path

from translations import ROWS

# These are the language names in their own scripts. Keep the same column order
# in translations.py so translators can compare one control across locales.
LANGUAGES = {
    "en": "English", "zh-CN": "简体中文", "hi": "हिन्दी", "es": "Español",
    "ar": "العربية", "fr": "Français", "bn": "বাংলা", "pt-BR": "Português (BR)",
    "ru": "Русский", "ur": "اردو", "id": "Bahasa Indonesia",
}


def match_language(tag):
    language = tag.lower().replace("_", "-").split("-")[0]
    return next((code for code in LANGUAGES if code.split("-")[0] == language), "en")


def windows_language():
    # Use the Windows display language, which can differ from regional formats.
    try:
        kernel = ctypes.windll.kernel32
        name = ctypes.create_unicode_buffer(85)
        if kernel.LCIDToLocaleName(kernel.GetUserDefaultUILanguage(), name, len(name), 0):
            return match_language(name.value)
    except (AttributeError, OSError):
        pass
    return "en"


def preference_file():
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return folder / "AirMic Studio" / "language.txt"


def preference():
    try:
        code = preference_file().read_text(encoding="ascii").strip()
        return code if code in LANGUAGES else None
    except (OSError, UnicodeError):
        return None


def save_preference(code):
    """None resumes automatic detection. Save only an explicit user choice."""
    path = preference_file()
    if code is None:
        path.unlink(missing_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="ascii")


TEXT = {lang: {} for lang in LANGUAGES}
for key, row in ROWS.items():
    for language, value in zip(LANGUAGES, row.split("|"), strict=True):
        TEXT[language][key] = value


class Labels:
    def __init__(self, selection):
        self.selection = selection
        self.lang = selection or windows_language()
        self.rtl = self.lang in {"ar", "ur"}
        self.font = {"hi": "Nirmala UI", "bn": "Nirmala UI", "ar": "Arial",
                     "ur": "Arial", "zh-CN": "Microsoft YaHei UI"}.get(self.lang, "Segoe UI")

    def __call__(self, key, **params):
        value = TEXT[self.lang][key]
        if self.rtl:
            # Tk on Windows defaults to a left-to-right paragraph even when
            # the first word is Arabic. Embed mixed text in its reading order
            # and keep device names and timecodes left to right within it.
            value = "\u202b" + value + "\u202c"
            params = {name: "\u202a" + str(v) + "\u202c" for name, v in params.items()}
        return value.format(**params)

    def menu_entries(self):
        return {self("auto"): None, **{name: code for code, name in LANGUAGES.items()}}

    def current_entry(self):
        return LANGUAGES.get(self.selection, self("auto"))
