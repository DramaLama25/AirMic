# Build and test AirMic Studio

This branch builds a matching Android and Windows pair. Studio uses a separate Android package. Sections 1–4 produce a receiver with a local stream and RNNoise. For the private USB input and DeepFilterNet3, complete the additional section below.

The Windows receiver embeds the Android APK for **Get Android app** and **Save APK**. Build Android first, then package the receiver. To install existing binaries, start with the [README](README.md).

**No Python installation required.** The standalone Windows EXE includes its own Python 3.12 runtime, libraries and the signed Android APK. You only need to install Python separately to build or run the Windows app from source.

## 1. Prepare a Windows 11 x64 checkout

Extract the source into a writable directory. Open PowerShell 7 at the directory containing this file, `android` and `pc`. Run the blocks below in order in the same shell. No administrator access, phone or virtual audio driver is needed for the build or automated checks.

Install these tools before you begin.

- A JDK 17 with `javac`, `java`, `jar` and `keytool`.
- Android SDK Platform 35 and Android SDK Build-Tools 35.0.0. These are separate packages in the Android SDK Manager. The scripts use the SDK tools directly.
- CPython 3.12 x64 with the Windows Python launcher and Tcl/Tk. The receiver imports `audioop`, which is absent from Python 3.13.

The first build downloads Python dependencies and the RNNoise wheel from PyPI, plus ZXing Core from Maven Central. Use an isolated environment. Stop if a command reports an error, particularly a failed checksum.

Set the first two paths to the actual **JDK root** and **Android SDK root** on your machine. Use absolute paths throughout because the scripts change directories. The call operator `&` runs an executable whose path may contain spaces.

~~~powershell
$jdk = 'C:\Program Files\Java\jdk-17'
$sdk = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
$tools = Join-Path $sdk 'build-tools\35.0.0'
$platform = Join-Path $sdk 'platforms\android-35\android.jar'
$repo = (Get-Location).Path
$signing = Join-Path (Split-Path -Parent $repo) 'AirMic-dev-signing'
$apk = Join-Path $repo 'pc\AirMic.apk'

Get-Item "$jdk\bin\javac.exe", "$tools\aapt2.exe", "$tools\lib\apksigner.jar", $platform -ErrorAction Stop
& "$jdk\bin\javac.exe" -version
$env:PYTHONPYCACHEPREFIX = $null
$env:PYTHONNOUSERSITE = '1'
py -3.12 -m venv .venv
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $python -c "import struct, sys, tkinter; assert sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8; print(sys.version)"
& $python -m pip install --no-compile -r .\pc\requirements.txt
& $python -m pip check
~~~

If you have no `py` launcher, substitute the full path of a Python 3.12 x64 executable for `py -3.12` when creating the environment.

## 2. Build the native audio codecs and Android APK

Studio uses [Xiph.Org Opus 1.6.1](https://opus-codec.org/downloads/) for the optional compressed transport. Both builds check the source archive against Xiph’s published SHA-256. Install the [Android NDK](https://developer.android.com/ndk/downloads) (tested with r30), CMake 3.31, Ninja and Visual Studio 2022 Build Tools with Desktop development with C++, CMake tools and the Windows SDK. Put CMake and Ninja on PATH or pass their absolute executable paths using the Android script’s -CMake and -Ninja options. Run these commands in the same PowerShell session after adjusting the NDK location.

~~~powershell
$ndk = Join-Path $sdk 'ndk\30.0.16248370'
.\android\opus\build.ps1 -Ndk $ndk
.\experiments\opus-windows\build.ps1 -WorkDir "$repo\build\opus-windows"
& $python .\pc\test_opus_codec.py
if ($LASTEXITCODE) { throw 'Opus codec tests failed' }
~~~

The Android script builds an encoder for arm64-v8a, armeabi-v7a, x86_64 and x86 under android/deps/opus. It uses 16 KiB ELF alignment. The Windows script builds pc/opus.dll. Both packages retain the upstream notices. No separate codec installation is needed on the phone or PC. For details see [the Windows codec build](experiments/opus-windows/README.md).

### Sign the APK

**Keep the signing directory private.** This example places it alongside the checkout. Use a new private path for your first development build. The [Android script](android/build.ps1) creates `AirMic.p12`, a plaintext `password.txt` and a temporary build directory there. Subsequent builds reuse that key. Keep both files out of version control, public logs and release archives.

~~~powershell
.\android\build.ps1 -Jdk $jdk -Tools $tools -Platform $platform -Signing $signing -Output $apk
& "$jdk\bin\java.exe" -jar "$tools\lib\apksigner.jar" verify --verbose --print-certs $apk
~~~

Look for successful signature verification and the signer certificate's SHA-256 digest. The APK at `pc\AirMic.apk` is signed with your own key. Android will reject an in-place update over a copy signed with a different key. Use a separate test device or emulator if you want to keep an existing installation.

## 3. Package the Windows receiver

~~~powershell
.\pc\build.ps1 -Python $python -Apk $apk
$exe = Join-Path $repo 'pc\dist\AirMic.exe'
Get-FileHash -Algorithm SHA256 -LiteralPath $apk, $exe
~~~

The [Windows script](pc/build.ps1) checks the pinned PyRNNoise wheel when fetching it, verifies the extracted `rnnoise.dll`, generates the icons and invokes PyInstaller. It replaces the existing executable in `pc\dist`. Close any running copy from that folder first. To run the interface from source after this step, use `& $python .\pc\app.py`.

## 4. Check the build

~~~powershell
.\android\test.ps1 -Jdk $jdk
& $python .\android\test\locales.py
if ($LASTEXITCODE -ne 0) { throw 'Android language checks failed' }
& $python .\android\test\themes.py
if ($LASTEXITCODE -ne 0) { throw 'Android contrast checks failed' }
& $python .\pc\test_languages.py
if ($LASTEXITCODE -ne 0) { throw 'Desktop language tests failed' }
& $python .\pc\test_theme.py
if ($LASTEXITCODE -ne 0) { throw 'Desktop contrast tests failed' }
foreach ($test in 'test_usb_cadence', 'test_routes', 'test_pcm_stream', 'test_link_stats', 'test_startup', 'test_qr_view', 'test_nearby', 'test_input_setup') {
    & $python ".\pc\$test.py"
    if ($LASTEXITCODE -ne 0) { throw "$test failed" }
}
& $python .\pc\test_airmic.py
if ($LASTEXITCODE -ne 0) { throw 'Windows tests failed' }
& $python .\pc\test_audio_regressions.py
if ($LASTEXITCODE -ne 0) { throw 'Audio regression tests failed' }
& $python .\pc\test_usb_mic.py
if ($LASTEXITCODE -ne 0) { throw 'USB worker tests failed' }
& $python .\pc\test_wireless.py
if ($LASTEXITCODE -ne 0) { throw 'UDP transport tests failed' }
& $python .\pc\test_endpoint.py
if ($LASTEXITCODE -ne 0) { throw 'Windows input metadata tests failed' }
& $python .\pc\test_deep_filter.py
if ($LASTEXITCODE -ne 0) { throw 'Noise reduction checks failed' }
& $python .\android\test\pc_test.py $jdk
if ($LASTEXITCODE -ne 0) { throw 'Phone and receiver integration test failed' }
~~~

- Android host tests exercise QR rotation, address checks, TLS certificate pinning, authentication, gain, limiting, sample conversion, duplicate or delayed notification commands and the choice between identically named microphones. They use the downloaded ZXing JAR and generate a disposable test certificate under `airmic-private\test-*` in the checkout. Exclude this directory from releases.
- Desktop language tests check all 11 menu entries, Windows locale matching, message placeholders and saved preferences. They use a temporary settings folder.
- Receiver tests cover filters, virtual cable selection, buffering, mute, authentication, reconnects and local WAV and APK delivery. Regression checks simulate split audio blocks during mute, incomplete buffers across reconnects, similar speaker names, delayed APK timers and USB helper failures. The USB worker tests use a fake helper and leave Windows devices alone. Expect `OK` from the Python test runner.
- The integration check runs a Java client against the Python receiver on loopback. Expect `PASS` and 4,800 matching stereo Float32 frames, live PCM16/24/Float32 switches, mono expansion and a round-trip reading. The framed PCM suite checks split reads, resets, quiet signals, queued audio on PC unmute, stale resume markers and rejected headers. The Windows hardware harness uses the same framed PCM v2 handshake. The link tests check probe expiry, authentication, UDP gaps, recovery and mute transitions. Build the Windows Opus DLL for the UDP integration case. It uses synthetic audio. Tests request separate, dynamically assigned ports for phone and APK connections so multiple runs can share a machine. The desktop app uses TCP 48765, optional APK transfer on TCP 48766 and UDP 48767 for nearby discovery and manual Find PC. Use `--no-nearby` to disable automatic replies. The startup tests use a hidden receiver on loopback to verify both display layouts, the two enabled speech filters, the RNNoise fallback and manual changes across network switches. The setup tests mock downloads and installer execution. The nearby tests use loopback peers.

For a manual check, run `& $exe`, test the expand button and **F11** on both QR codes, check that **Esc** returns to the same code and that expanding a download preserves the five-minute deadline. Next install the matching APK and follow the [connection steps](android/README.md). Verify that the enlarged pairing view closes when streaming begins. Check the phone and PC meters, mute, screen lock and reconnect. Verify a recording in the target application separately. Automated tests cannot confirm the acoustics, headset routing or Windows driver behavior on a particular device.

## Test the APK’s Opus path on an emulator

Use a running, disposable x86_64 Android emulator (tested on Android 15). The test refuses physical devices. Substitute the emulator serial shown by adb devices. Supply --port if your ADB server uses a different port. This check uses no physical mic, camera, speaker or USB/IP device.

~~~powershell
& $python -B .\android\test\opus_emulator.py --adb "$sdk\platform-tools\adb.exe" --serial emulator-5554 --jdk $jdk --platform $platform --tools $tools --apk $apk
if ($LASTEXITCODE) { throw 'Android Opus test failed' }
~~~

The test loads the signed APK classes and the packaged JNI library in the emulator. It pushes only a temporary harness, the APK and its x86_64 library, then removes the three files. The probe sends synthetic tones to a loopback receiver through the emulator’s host alias. Verify channel order, mute, resume and silence. Test nearby confirmation, early decline, retry and manual pairing on an isolated receiver. Test the UI separately by adding the widget and tile, starting, muting, stopping and reconnecting. Confirm closing the shortcut leaves capture active, and dismissing the main task stops it.

## Checking desktop translations

PyInstaller bundles [the translation table](pc/translations.py) and [language selection code](pc/i18n.py) through ordinary Python imports. Edit the UTF-8 table in the column order shown at the top and preserve the named placeholders. Run `& $python .\pc\test_languages.py` after edits. Rebuild the EXE to include the changes.

While connected, try several languages in the top menu. Check the pairing instructions, active timer, output and speaker selection, mute state and gain. Verify that changing language leaves the session running. Check Arabic and Urdu reading order, Bengali and Hindi character shaping, Chinese glyphs and long labels at different Windows display scales. Restart AirMic to confirm your choice persists. **Auto (Windows)** clears `%LOCALAPPDATA%\AirMic Studio\language.txt` and follows the Windows display language with English as the fallback. Windows supplies its own device names and system dialogs.

## Desktop packaging and appearance

The [local PyInstaller hooks](pc/hooks/) select standard Windows x64 PortAudio and the Windows WebRTC audio processor. The packaged app ignores the optional ASIO flag in its own process. Test light and dark application settings while connected on both systems. Check QR contrast, input menus, sliders, echo and mute. Confirm changing appearance preserves the active stream.

## Private Studio build with both helpers

Use a recent stable Rust x64 MSVC toolchain, Visual C++ build tools and Windows SDK. Start in the repository root with the variables from sections 1–4. Keep Cargo's environment and cache consistent through the notice generation step. Stop if a command fails. The build downloads locked Rust dependencies and the [pinned model](experiments/denoise/README.md).

~~~powershell
$env:CARGO_ENCODED_RUSTFLAGS = "--remap-path-prefix=$env:USERPROFILE=local"
$env:CARGO_TARGET_DIR = "$repo\build\studio"
$usb = 'experiments/usb-mic/Cargo.toml'
$df = 'experiments/denoise/Cargo.toml'
foreach ($manifest in $usb, $df) {
    cargo build --release --locked --manifest-path $manifest
    if ($LASTEXITCODE) { throw 'Rust build failed' }
    cargo test --release --locked --offline --manifest-path $manifest
    if ($LASTEXITCODE) { throw 'Rust tests failed' }
}
$helper = "$env:CARGO_TARGET_DIR\release\airmic-usb.exe"
$denoise = "$env:CARGO_TARGET_DIR\release\airmic-denoise.exe"
& $python -B experiments/denoise/notices.py "$repo\pc\licenses\DeepFilterNet.txt"
if ($LASTEXITCODE) { throw 'Notice generation failed' }
& $python -B pc/test_deep_filter.py --helper $denoise
if ($LASTEXITCODE) { throw 'Real model test failed' }
.\pc\build.ps1 -Python $python -Apk $apk -UsbHelper $helper -DenoiseHelper $denoise
Get-FileHash -Algorithm SHA256 -LiteralPath $apk, $exe
~~~

For this Windows 0.4.2 fix, bundle the unchanged Studio 0.4.1 APK. Run the [minimize and restore test](docs/DRIVER.md#check-audio-delivery-while-minimized) with the packaged receiver.

Name the private copies **AirMic-Studio.exe** and **AirMic-Studio.apk**. The APK embedded as `AirMic.apk` is the same Studio package. Omit `-UsbHelper` for a driver-free build. Omit `-DenoiseHelper` to use RNNoise alone. Check the [driver prerequisites](docs/DRIVER.md#reproduce-the-private-test) before using the optional hardware test. Never redistribute binaries with the shared test USB ID. The Windows EXE is unsigned.
