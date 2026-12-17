# AirMic · Android microphone for Windows

Use an Android phone as a Windows microphone over your home network. Put the phone on your desk or use a wired, USB or Bluetooth headset connected to the phone. The PC can reduce background noise and cancel sound picked up from your speakers.

[Download for Windows and Android](https://github.com/DramaLama25/AirMic/releases/latest) · [Installation website](https://dramalama25.github.io/AirMic/)

**No Python installation required.** The standalone Windows EXE includes its own Python 3.12 runtime, libraries and the signed Android APK. You only need to install Python separately to build or run the Windows app from source.

**AI disclosure** — OpenAI Codex generated the original AirMic code, tests, documentation and translations under the direction of [DramaLama25](https://github.com/DramaLama25), who defined the features, tested the microphone on a real PC and phone and reported problems. Third-party components have their own authors and licenses. The project has had no independent security audit or native-speaker review.

[Install AirMic in 11 languages](docs/install/README.md) · [Settings and troubleshooting](docs/USER-GUIDE.md) · [Build from source](BUILD.md) · [Contribute](CONTRIBUTING.md)

## Languages and appearance

The Windows app, Android app, notification controls and [setup guides](docs/install/README.md) are available in English, Simplified Chinese, Hindi, Spanish, Arabic, French, Bengali, Brazilian Portuguese, Russian, Urdu and Indonesian. Each app follows the light or dark appearance on its own device. Use the language menu on Windows or the app language settings on Android 13 and later.

## Choose where your voice goes

| Destination | What you need |
| --- | --- |
| Discord, games, voice chat or a Windows microphone picker | A compatible virtual audio cable. The optional VAC Lite setup has [private home use restrictions](https://vac.muzychenko.net/en/download.htm). |
| OBS Studio, VLC or another app that accepts a live WAV URL | The local stream built into AirMic. No added audio driver. |
| Your own headphones | Select them in the Windows receiver at low volume for a quick sound check. |

AirMic itself is free and MIT-licensed. The Windows app does not bundle VAC. If you already have a compatible cable, keep using it. The [recording-only USB prototype](docs/DRIVER.md) on this branch passed shared-mode capture tests on one Windows 11 PC. The public 1.3 download does not include that prototype.

## First sound check

1. On a trusted private network, open the receiver on **Windows 11 x64**. Install the matching APK on **Android 8 or later**. Source checkouts need a [build](BUILD.md) first.
2. Scan the pairing code **inside the Android app**, confirm the PC address and start the microphone. Speak and check both meters. Keep the QR private.
3. For calls, route the receiver to your cable. In the call app, select the recording end of the same cable as your mic and leave playback on your usual headphones or speakers.

On a desk, try **Hands-free** with automatic gain. If the other person hears their voice coming back, select the speakers carrying the call next to **Echo cancellation** and switch it on. [How to tune the audio](docs/USER-GUIDE.md)

## How it works

The Android app sends mono PCM over a pinned TLS connection. The Windows receiver applies filters in 10 ms blocks and sends the result to the selected device and any local stream clients. AirMic uses no account, cloud relay or analytics. The optional APK transfer uses plain HTTP on your LAN. USB file transfer avoids that exposure.

- [Android capture and routing](android/README.md)
- [Audio path, privacy and protocol](docs/DESIGN.md)
- [Release and review checklist](CONTRIBUTING.md)
- [MIT license](LICENSE) · [Android notices](android/NOTICES.txt) · [Windows licenses](pc/licenses/)

This is an early release. The Windows executable is unsigned. Audio quality depends on your phone, headset profile, network and room. Real-device feedback is particularly useful for Bluetooth routing, echo cancellation and translated layouts.
