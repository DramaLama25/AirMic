# AirMic Studio · Android stereo microphone for Windows

**Experimental branch** · [Quick start in 11 languages](docs/STUDIO-START.md) · [Set up Studio](docs/STUDIO.md) · [Build both apps](BUILD.md) · [Windows USB input](docs/DRIVER.md)

Turn an Android 8+ phone, headset or external mic into a Windows recording input over Wi-Fi or USB tethering. Studio checks for stereo on each mic and preset. Uncompressed streaming defaults to 48 kHz Float32. Select PCM24 or PCM16 on the phone to reduce traffic during a call. Windows shows the live format, round-trip time and, with Opus, packet loss. On congested Wi-Fi you can choose encrypted Opus with one-frame loss recovery. You can also start, mute and stop a paired mic with Quick Settings or the home-screen widget. Use the local WAV stream in OBS or the private USB/IP test input for calls. Noise reduction and a 90 Hz low-cut filter start enabled on Windows. Studio selects DeepFilterNet3 when bundled and RNNoise otherwise. You can turn either filter off or enable speaker echo cancellation.

Use the matching **AirMic Studio** apps. Studio installs alongside AirMic on Android. Close other receivers on Windows. The standalone Windows 0.4.2 EXE bundles Python and the Studio 0.4.1 APK. If you already have the 0.4.1 APK, update only Windows. See the guide for [live format changes and connection readings](docs/STUDIO.md#stream-bit-depth-and-connection-readings). Click either [QR code](docs/STUDIO.md#enlarge-either-qr-code) or press **F11** to make it fullscreen. Tap the nearby PC on your phone, compare both codes and approve on both screens. QR and PIN pairing are also available. If Windows needs the USBip client, the optional setup button checks the vendor download before opening its installer.

The USB helper uses a shared private test ID. **Do not distribute the USB-enabled EXE or helper.** See [test results and limitations](docs/STUDIO.md#what-was-checked). The [public downloads](https://github.com/DramaLama25/AirMic/releases/latest) and [translated installation website](https://dramalama25.github.io/AirMic/) cover the earlier AirMic version. They cannot pair with Studio.

**AI disclosure** — OpenAI Codex generated the original AirMic code, tests, documentation and translations under the direction of [DramaLama25](https://github.com/DramaLama25), who defined the features, tested the microphone on a real PC and phone and reported problems. Third-party components have their own authors and licenses. The project has had no independent security audit or native-speaker review.

- [Phone input and permissions](android/README.md)
- [Voice controls and troubleshooting](docs/USER-GUIDE.md)
- [Audio path, privacy and protocol](docs/DESIGN.md)
- [DeepFilterNet3 packaging and tests](experiments/denoise/README.md)
- [Release and review checklist](CONTRIBUTING.md)
- [MIT license](LICENSE) · [Android notices](android/NOTICES.txt) · [Windows licenses](pc/licenses/)

The current Windows executable is unsigned. AirMic uses no account, cloud relay or analytics. Optional Android installer transfer uses HTTP on the selected network. Use USB file transfer on untrusted networks.
