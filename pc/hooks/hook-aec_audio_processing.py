"""Include just the Windows WebRTC audio processor alongside its Python wrapper."""
from pathlib import Path
from PyInstaller.utils.hooks import get_module_file_attribute

dll = Path(get_module_file_attribute("aec_audio_processing")).parent / "files" / "webrtc-audio-processing-2-1.dll"
binaries = [(str(dll), "aec_audio_processing/files")]
