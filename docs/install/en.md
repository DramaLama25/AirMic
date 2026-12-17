# Use your phone as a Windows microphone

You’ll need Windows 11 x64 and Android 8 or later. Pick a language at the top of AirMic on Windows. The phone follows Android. On Android 13 or later, you can also choose Settings → Apps → AirMic → Language.

AirMic follows the light or dark theme on each device. The phone and PC can use different themes.

The standalone Windows EXE bundles Python and its libraries. You don’t need to install Python or run any commands.

## Connect your phone

1. Join the same trusted home network. Open `AirMic.exe` on your PC. This build is unsigned. Allow firewall access on private networks only.
2. Copy `AirMic.apk` to the phone over USB and open it. If you grant your file manager permission to install apps, revoke it afterwards. Alternatively, choose **Get Android app** on the PC and scan with the phone’s regular camera. That temporary download uses unencrypted HTTP. Then click **Back to pairing**.
3. In AirMic on the phone, tap **Scan pairing QR code**, allow camera access and scan the private pairing code. Check the PC address. Never share this code.
4. Tap **Start microphone** and allow microphone access. Speak and check both meters. Enable notifications to use **Mute** and **Stop** from the notification. Stop releases the mic.

## Get sound into a call

Keep your existing virtual cable if you have one. Otherwise, **Set up Windows mic** offers [VAC Lite](https://vac.muzychenko.net/en/download.htm), a proprietary driver free only for private home use unrelated to income. Check your default speakers after installation.

Select **Line 1 (Virtual Audio Cable)** under **Audio output** in AirMic and as the **microphone** in your call app. Use separate speakers or headphones. Try the app’s mic test. If the meters move but the call is silent, close other apps using the cable and click **Refresh**.

For OBS, choose **Copy local stream URL** and paste it into a Media Source with Local File unchecked. No extra driver is needed.

## Fine-tune the sound

In **Mic settings**, try **Hands-free** for a phone on a desk. For earbuds, connect them to the phone, enable Bluetooth calls and choose them under **Input**. If pairing fails, reopen the receiver and scan the new code.

OpenAI Codex generated the AirMic code and translations under human direction. The translations haven’t had independent native-speaker review.
