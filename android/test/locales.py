"""Check Android resource coverage without an SDK, network, or signing key."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
resources = root / "res"

# Android retains the historical 'in' resource qualifier for Indonesian.
# English lives in the default resources so unsupported locales have a fallback.
folders = {
    "en": "values", "zh-Hans-CN": "values-zh-rCN", "hi": "values-hi",
    "es": "values-es", "ar": "values-ar", "fr": "values-fr",
    "bn": "values-bn", "pt-BR": "values-pt-rBR", "ru": "values-ru",
    "ur": "values-ur", "id": "values-in",
}
name = "{http://schemas.android.com/apk/res/android}name"
languages = [e.attrib[name] for e in ET.parse(resources / "xml/locales_config.xml").getroot()]
if sorted(languages) != sorted(folders):
    raise ValueError(f"Android language list differs from expected locales: {languages}")


def read_strings(folder):
    messages = {}
    for node in ET.parse(resources / folder / "strings.xml").findall("string"):
        key = node.attrib["name"]
        text = (node.text or "").strip()
        if not text or key in messages:
            raise ValueError(f"{folder}: empty or duplicate string {key}")
        # A translation can reorder numbered arguments but cannot lose one,
        # duplicate it, or introduce formatting instructions of its own.
        specifier = r"%[1-9][0-9]*\$s"
        if "%" in re.sub(specifier, "", text):
            raise ValueError(f"{folder}: unexpected format in {key}")
        messages[key] = sorted(re.findall(specifier, text))
    return messages


base = read_strings(folders["en"])
for folder in folders.values():
    actual = read_strings(folder)
    for key in base.keys() | actual.keys():
        if base.get(key) != actual.get(key):
            raise ValueError(f"{folder}: string or placeholders differ for {key}")

java = "\n".join(f.read_text(encoding="utf-8") for f in (root / "src").glob("*.java"))
used = set(re.findall(r"\bR\.string\.(\w+)", java))
if used != set(base):
    raise ValueError(f"Check unused or missing resource IDs: {used ^ set(base)}")
print(f"PASS: {len(languages)} languages, {len(base)} strings each, all placeholders match.")
