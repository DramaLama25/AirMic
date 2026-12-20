# Optional DeepFilterNet3 noise reduction

AirMic Studio can run [DeepFilterNet3](https://github.com/Rikorose/DeepFilterNet/tree/978576aa8400552a4ce9730838c635aa30db5e61)
in a separate local Windows process. The model runs on the CPU and ships
inside `airmic-denoise.exe`. The helper reads and writes anonymous pipes.
It opens no network ports and saves no recordings.

The Studio receiver starts with noise reduction and a 90 Hz low-cut filter
enabled. Studio selects DeepFilterNet3 if packaged and RNNoise otherwise.
RNNoise handles audio while the model loads. A
missing helper or invalid response switches processing back to RNNoise.
The same fallback applies if startup takes over ten seconds, a response
takes over 40 ms or accumulated processing delay reaches 80 ms.
Toggle the option off
and on to retry. Turning noise reduction off or disconnecting the phone
closes the helper.

DeepFilterNet3 targets speech. Music and very quiet sounds can suffer.
The model adds about **30 ms** of audio delay to this stream, measured
with synthetic noise. The 24 dB attenuation limit applies to active
frames. When the input power falls below `1e-7`, the helper treats that
input as quiet and lets up to three buffered 10 ms blocks finish playing
on schedule. Continued quiet produces digital silence. An explicit mute
or receiver reset discards the buffered audio immediately. Older PCM
streams use all-zero packets to signal mute.

## Build and check

Use Windows x64, stable Rust for `x86_64-pc-windows-msvc`, the Visual C++
build tools with the Windows SDK, and the [receiver environment](../../BUILD.md)
including the verified `pc/rnnoise.dll`. Run these PowerShell commands in
the repository root with `$python` pointing to the receiver's Python 3.12
executable. Use a fresh shell and an empty build directory. The first
Cargo build fetches the locked Rust dependencies and the upstream model.

```powershell
$manifest = 'experiments/denoise/Cargo.toml'
$env:CARGO_TARGET_DIR = "$PWD\build\denoise"
$env:CARGO_ENCODED_RUSTFLAGS = "--remap-path-prefix=$env:USERPROFILE=local"
$helper = "$env:CARGO_TARGET_DIR\release\airmic-denoise.exe"
cargo build --release --locked --manifest-path $manifest
cargo test --locked --offline --manifest-path $manifest
cargo test --release --locked --offline --manifest-path $manifest
& $python -B pc/test_deep_filter.py --helper $helper -v
& $python -B experiments/denoise/notices.py "$env:CARGO_TARGET_DIR\DeepFilterNet.txt"
```

Stop on any error. The Python tests use synthetic tones and noise to check
channel separation, attenuation, delay, quiet gaps, mute and recovery. They simulate
worker failures without opening an audio device. Without `--helper`, the
real-model tests only run if a helper exists beside `pc/deep_filter.py`.
For a local source run, place the built helper there.

The pinned [libDF processing loop](https://github.com/Rikorose/DeepFilterNet/blob/978576aa8400552a4ce9730838c635aa30db5e61/libDF/src/tract.rs#L503-L634)
skips quiet frames without advancing its internal buffers. To advance them,
the helper supplies two zero audio rows and an extra row for the input
power check. Both the analysis and synthesis loops stop at the model's
two channels. The third row never reaches either audio channel. The model
uses the default shared mean gain mask. Before changing the upstream
revision or mask setting, review those loops and run the Rust tests in
both profiles. They check that the extra row leaves both audio channels
bit-for-bit identical under all four gain and filtering modes.

## Source and notices

The [AirMic MIT license](../../LICENSE) covers this wrapper. The pinned
[upstream license](https://github.com/Rikorose/DeepFilterNet/blob/978576aa8400552a4ce9730838c635aa30db5e61/LICENSE)
offers MIT or Apache 2.0 for DeepFilterNet by Hendrik Schröter and contributors.
The `default-model` feature embeds the upstream `models/DeepFilterNet3_onnx.tar.gz`
from v0.5.6. `notices.py` checks the pinned revision and model SHA-256,
then collects the licenses from Cargo's local dependency sources. Use the
same Cargo cache as the build. Include the generated `DeepFilterNet.txt`
and AirMic license in any package containing the helper. Check the
packaged files for private build paths before distribution.

## Pipe format

The helper sends `READY DF3 48000 F32LE2 480` followed by LF after loading.
Each request contains one ASCII byte, `F` for the next block or `R` to reset
before processing, followed by 3,840 bytes. Each reply is 3,840 bytes.
Audio is interleaved left then right, little-endian Float32, 480 frames
at 48 kHz. Only one request may be outstanding. EOF ends the process.
