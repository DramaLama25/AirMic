"""Check AirMic's day and night resource colors without a device or SDK."""
from pathlib import Path
import xml.etree.ElementTree as ET

res = Path(__file__).resolve().parents[1] / "res"


def luminance(rgb):
    channels = [v / 255 for v in bytes.fromhex(rgb.removeprefix("#"))]
    r, g, b = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
    return .2126 * r + .7152 * g + .0722 * b


for folder in ("values", "values-night"):
    palette = ET.parse(res / folder / "colors.xml")
    colors = {e.attrib["name"]: luminance(e.text) for e in palette.findall("color")}

    def contrast(foreground, background, minimum):
        darker, lighter = sorted((colors[foreground], colors[background]))
        ratio = (lighter + .05) / (darker + .05)
        if ratio < minimum:
            raise ValueError(f"{folder}: {foreground} on {background} is only {ratio:.2f}:1")

    for surface in ("surface", "background"):
        for label in ("text", "secondary_text", "accent", "warning", "stop_text"):
            contrast(label, surface, 4.5)
        contrast("idle_meter", surface, 3)
    contrast("on_accent", "accent", 4.5)
    print(f"PASS: {folder} text, buttons and meter contrast")
