# Windows Opus codec for AirMic Studio

The optional receiver codec uses the Float32 API in
[Xiph.Org libopus 1.6.1](https://opus-codec.org/downloads/). It runs
locally on the CPU. Opus compresses audio with some loss of detail.
For testing, the host encoder uses stereo at a constant 128 kbit/s.
Studio 0.2 uses a fixed 160-byte packet for each 10 ms block. The low-level decoder can accept variable-size packets, but the network protocol enforces the fixed size.

## Build from source

Use Windows x64, Visual Studio 2022 with the C++ desktop workload, CMake
tools and Windows SDK, plus the [receiver Python environment](../../BUILD.md).
In PowerShell at the repository root, set `$python` to the path to its
Python 3.12 executable and run the following commands.

```powershell
& ./experiments/opus-windows/build.ps1 -WorkDir "$PWD/build/opus"
& $python -B ./pc/test_opus_codec.py -v
```

The build script downloads [the upstream source archive](https://downloads.xiph.org/releases/opus/opus-1.6.1.tar.gz)
over HTTPS and checks the SHA-256 published on the Opus downloads page.

```text
6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1
```

For offline builds place the verified `opus-1.6.1.tar.gz` in the work
directory first. Each run extracts into a new directory, checks the
license, builds a release DLL with the static C runtime and SSE2 baseline,
and remaps absolute paths in diagnostics. It replaces `pc/opus.dll` and
prints its SHA-256. Stop on any error or skipped codec test. The tests
exercise real stereo tones, constant bitrate, malformed packets, packet
loss concealment, reset and shutdown without using audio devices.

Two clean builds in different paths with MSVC 19.44.35230, CMake
3.31.6-msvc6 and Windows SDK 10.0.26100.0 produced the following DLL hash.
Other toolchain versions may produce different binaries.

```text
3f9cee03895d0b24738d8107f340acd83a921d7f0d7b62468e842a5350e7436d
```

## Format and packaging

Each packet covers 480 samples per channel at 48 kHz, or 10 ms. Pass
one raw Opus packet of 1–500 bytes to `Decoder.decode`. It returns
3,840 bytes of interleaved little-endian Float32, left then right.
The test encoder emits 160 bytes per packet. See the upstream
[decoder API](https://opus-codec.org/docs/opus_api-1.6/group__opus__decoder.html)
for packet timing and loss concealment.

Create one decoder per stream. Studio recovers a single lost block using
the next packet. It avoids speech prediction across mute boundaries. Reset the decoder on mute,
stream changes and long gaps, then close it on disconnect. The wrapper
rejects invalid packet sizes, durations and decoder errors. Opus has no
built-in packet integrity check, so a changed payload can still decode.

Bundle the built DLL beside `opus_codec.py` and include
[Opus.txt](../../pc/licenses/Opus.txt), the original upstream `COPYING`
file with its copyright, redistribution conditions and patent links.
The source archive, DLL and build trees stay out of version control.
