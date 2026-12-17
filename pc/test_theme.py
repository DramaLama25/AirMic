"""Verify the light and dark palettes without starting AirMic or changing Windows."""
import unittest

import theme


def luminance(color):
    def linear(channel):
        x = channel / 255
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    r, g, b = map(linear, bytes.fromhex(color[1:]))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class ThemeTests(unittest.TestCase):
    def check_contrast(self, foreground, background, minimum=4.5):
        for i, mode in enumerate(("light", "dark")):
            fg = foreground[i] if isinstance(foreground, tuple) else foreground
            bg = background[i]
            with self.subTest(mode=mode, fg=fg, bg=bg):
                low, high = sorted((luminance(fg), luminance(bg)))
                self.assertGreaterEqual((high + 0.05) / (low + 0.05), minimum)

    def test_text_and_buttons(self):
        for base in (theme.BACKGROUND, theme.PANEL):
            for label in (theme.TEXT, theme.SUBTLE, theme.ACCENT):
                self.check_contrast(label, base)
        self.check_contrast(theme.MUTED, theme.BACKGROUND)
        for field in (theme.FIELD, theme.HOVER):
            self.check_contrast(theme.TEXT, field)
        for button in (theme.ACCENT, theme.ACCENT_HOVER):
            self.check_contrast(theme.ON_ACCENT, button)
        for button in (theme.MUTE_BUTTON, theme.MUTE_HOVER):
            self.check_contrast(theme.ON_MUTE, button)

    def test_controls_and_meter(self):
        for track in (theme.SWITCH_OFF, theme.ACCENT):
            self.check_contrast(theme.ON_ACCENT, track, 3)
            self.check_contrast(theme.SWITCH_HOVER, track, 3)
        for fill in (theme.CLIPPING, theme.ACCENT):
            self.check_contrast(fill, theme.FIELD, 3)


if __name__ == "__main__":
    unittest.main()
