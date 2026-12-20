"""Collect the exact dependency notices for a locked Windows release build."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REVISION = "978576aa8400552a4ce9730838c635aa30db5e61"
MODEL = "DeepFilterNet3_onnx.tar.gz"
SHA256 = "c94d91f70911001c946e0fabb4aa9adc37045f45a03b56008cb0c8244cb63616"


def collect():
    metadata = json.loads(subprocess.check_output([
        "cargo", "metadata", "--locked", "--offline", "--format-version=1",
        "--filter-platform=x86_64-pc-windows-msvc", "--manifest-path", str(HERE / "Cargo.toml")
    ]))
    notices = {}
    packages = sorted(metadata["packages"], key=lambda p: (p["name"], p["version"]))
    model_checked = False
    for package in packages:
        if package["name"] == "airmic-denoise":
            continue
        base = Path(package["manifest_path"]).parent
        name = f'{package["name"]} {package["version"]} ({package["license"]})'
        if package["name"] == "deep_filter":
            archive = base.parent / "models" / MODEL
            if (not package["source"].endswith("#" + REVISION)
                    or hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256):
                raise ValueError("Unexpected DeepFilterNet revision or model")
            model_checked = True

        files = sorted(path for path in base.iterdir() if path.is_file()
                       and path.name.lower().startswith(("license", "licence", "copyright",
                                                         "copying", "unlicense", "notice")))
        if not files:
            raise ValueError(f"No bundled license for {name}")
        for path in files:
            content = path.read_text(encoding="utf-8-sig").strip()
            if not content:
                raise ValueError(f"Empty {path.name} in {name}")
            notices.setdefault(content, []).append(f"{name} / {path.name}")

    if not model_checked:
        raise ValueError("Missing embedded model")
    sections = [
        "AirMic Studio optional denoiser\n"
        "DeepFilterNet3 by Hendrik Schröter and contributors, version 0.5.6\n"
        f"https://github.com/Rikorose/DeepFilterNet/tree/{REVISION}\n"
        f"Embedded model: models/{MODEL}\nSHA-256: {SHA256}\n"
        "The full upstream notices follow, including build dependencies.\n"
        "Identical license texts are grouped together."
    ]
    for content, sources in notices.items():
        sections.append("\n".join(sources) + "\n\n" + content)
    return ("\n\n" + "=" * 72 + "\n\n").join(sections) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    target = parser.parse_args().output
    target.write_text(collect(), encoding="utf-8", newline="\n")
    print(f"Verified the model and wrote {target.name}")
