# Use your phone as a Windows microphone

This guide covers the private USB test with AirMic 1.4-dev for Windows and AirMic 1.2 for Android. The public Windows 1.3 release has no USB option. Windows sees a virtual USB microphone while the phone sends audio over Wi-Fi.

You’ll need Windows 11 x64 and Android 8 or later. Pick a language at the top of AirMic on Windows. The phone follows Android. On Android 13 or later, you can also choose Settings → Apps → AirMic → Language.

AirMic follows the light or dark theme on each device. The phone and PC can use different themes.

The standalone Windows EXE bundles Python and its libraries. You don’t need to install Python or run any commands.

## Prepare Windows for calls

Skip this step if you only use the OBS stream or if the USB/IP client is already installed. Before setup, create a Windows restore point and finish any transfers to or from USB drives. Setup restarts USB 3.0 root hubs, so connected devices may briefly disconnect.

Download the signed x64 installer from [usbip-win2 0.9.8.1](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1). Run the installer as administrator and select `Main Files` and `Client`. Restart Windows if prompted.

## Connect your phone

1. Join the same trusted home network. Open `AirMic.exe` on your PC. This build is unsigned. Allow firewall access on private networks only.
2. Copy `AirMic.apk` to the phone over USB and open it. If you grant your file manager permission to install apps, revoke it afterwards. Alternatively, choose **Get Android app** on the PC and scan with the phone’s regular camera. That temporary download uses unencrypted HTTP. Then click **Back to pairing**.
3. In AirMic on the phone, tap **Scan pairing QR code**, allow camera access and scan the private pairing code. Check the PC address. Never share this code.
4. Tap **Start microphone** and allow microphone access. Speak and check both meters. Enable notifications to use **Mute** and **Stop** from the notification. Stop releases the mic.

## Get sound into a call

Each time you open AirMic on Windows, choose **AirMic USB mic** under **Audio output**. In your call app, select `Line (AirMic)` as the microphone. Windows may add a number, as in `Line (2- AirMic)`. Keep your usual headphones or speakers selected for playback.

Speak and check the call app’s input meter. Mute the mic in AirMic on the phone, check that the meter drops, then unmute it. If the input is missing, click **Refresh** in AirMic and reopen the microphone list in the call app.

For OBS, choose **Copy local stream URL** and paste it into a Media Source with Local File unchecked. No extra driver is needed.

## Fine-tune the sound

In **Mic settings**, try **Hands-free** for a phone on a desk. For earbuds, connect them to the phone, enable Bluetooth calls and choose them under **Input**. If pairing fails, reopen the receiver and scan the new code.

OpenAI Codex generated the AirMic code and translations under human direction. The translations haven’t had independent native-speaker review.
