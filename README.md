# AirMic · Android microphone for Windows

Use an Android phone as a Windows microphone over your home network. Put the phone on your desk or use a wired, USB or Bluetooth headset connected to the phone. The PC can reduce background noise and cancel sound picked up from your speakers.

[Download for Windows and Android](https://github.com/DramaLama25/AirMic/releases/latest) · [Installation website](https://dramalama25.github.io/AirMic/)

**No Python installation required.** The standalone Windows EXE includes its own Python 3.12 runtime, libraries and the signed Android APK. You only need to install Python separately to build or run the Windows app from source.

**AI disclosure** — OpenAI Codex generated the original AirMic code, tests, documentation and translations under the direction of [DramaLama25](https://github.com/DramaLama25), who defined the features, tested the microphone on a real PC and phone and reported problems. Third-party components have their own authors and licenses. The project has had no independent security audit or native-speaker review.

[Install AirMic in 11 languages](docs/install/README.md) · [Settings and troubleshooting](docs/USER-GUIDE.md) · [Build from source](BUILD.md) · [Contribute](CONTRIBUTING.md)

## Languages and appearance

The Windows app, Android app, notification controls and [setup guides](docs/install/README.md) are available in English, Simplified Chinese, Hindi, Spanish, Arabic, French, Bengali, Brazilian Portuguese, Russian, Urdu and Indonesian. Each app follows the light or dark appearance on its own device. Use the language menu on Windows or the app language settings on Android 13 and later.

## Choose where your voice goes

The [public installation site](https://dramalama25.github.io/AirMic/) covers Windows 1.3. The [11 guides on this branch](docs/install/README.md) cover the private 1.4-dev build. This branch contains [Android 1.2.1](android/README.md) for testing the mute controls and external mic selection. It works with the existing Windows receiver. The separate Windows USB test package still includes Android 1.2. Windows sees a virtual USB microphone while your phone sends audio over Wi-Fi.

| Destination | What you need |
| --- | --- |
| Windows 1.3 · Calls, games and chat | A compatible virtual audio cable. See the [1.3 guide](https://github.com/DramaLama25/AirMic/blob/v1.3.0/docs/USER-GUIDE.md). |
| Windows 1.4-dev · Private USB test | A [receiver built with the USB helper](docs/DRIVER.md) and a separately installed USB/IP client. Choose **AirMic USB mic** in AirMic and **Line (AirMic)** in your call app. This route needs no virtual audio cable. |
| OBS Studio, VLC or another app that accepts a live WAV URL | The local stream built into AirMic. No added audio driver. |
| Your own headphones | Select them in the Windows receiver at low volume for a quick sound check. |

AirMic is free and MIT-licensed. The 1.4-dev receiver leaves driver installation to you and works with compatible cables already on your PC. The USB prototype uses a shared test identifier and is excluded from the public download. See [what worked on the test PC and what remains unverified](docs/DRIVER.md#results-and-limitations).

## First sound check

1. On a trusted private network, open the receiver on **Windows 11 x64**. Install the matching APK on **Android 8 or later**. Source checkouts need a [build](BUILD.md) first.
2. Scan the pairing code **inside the Android app**, confirm the PC address and start the microphone. Speak and check both meters. Keep the QR private.
3. For calls, [match the receiver output to the call app’s microphone](docs/USER-GUIDE.md#calls-games-and-chat). Keep playback on your usual headphones or speakers. Speak into the phone and check the call app’s input meter.

On a desk, try **Hands-free** with automatic gain. If the other person hears their voice coming back, select the speakers carrying the call next to **Echo cancellation** and switch it on. [How to tune the audio](docs/USER-GUIDE.md)

## How it works

The Android app sends mono PCM over a pinned TLS connection. The Windows receiver applies filters in 10 ms blocks and sends the result to the selected device and any local stream clients. AirMic uses no account, cloud relay or analytics. The optional APK transfer uses plain HTTP on your LAN. USB file transfer avoids that exposure.

- [Android capture and routing](android/README.md)
- [Audio path, privacy and protocol](docs/DESIGN.md)
- [Release and review checklist](CONTRIBUTING.md)
- [MIT license](LICENSE) · [Android notices](android/NOTICES.txt) · [Windows licenses](pc/licenses/)

This is an early release. The Windows executable is unsigned. Audio quality depends on your phone, headset profile, network and room. Real-device feedback is particularly useful for Bluetooth routing, echo cancellation and translated layouts.
