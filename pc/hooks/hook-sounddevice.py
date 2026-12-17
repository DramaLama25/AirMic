"""Only the non-ASIO PortAudio library for our Windows x64 target is needed."""
from pathlib import Path
from PyInstaller.utils.hooks import get_module_file_attribute

dest = "_sounddevice_data/portaudio-binaries"
dll = Path(get_module_file_attribute("sounddevice")).parent / dest / "libportaudio64bit.dll"
binaries = [(str(dll), dest)]
