# AirMic 1.2.1 for Android

AirMic sends one microphone channel to a Windows receiver over your private network. The app requires Android 8.0 (API 26) or later and targets Android 15 (API 35). It does not require Google Play services.

**AI disclosure.** OpenAI Codex generated the AirMic Android implementation, tests and documentation with direction from the project owner. The QR decoder is the separately licensed ZXing library. Review the code and test your own hardware before relying on it, especially when switching microphones or handling sensitive audio.

See [Build and test AirMic](../BUILD.md) for tool setup and build commands. Keep your APK signing key and its password private. Android accepts an in-place update when the package and signing identity match and the version is compatible. If your locally signed build uses a different key, uninstalling the previous app clears its saved settings.

## Appearance and language

AirMic automatically follows Android’s light or dark theme, including scheduled changes. Use your phone’s display settings to change it. Older devices that do not report a night mode use the light theme. The camera preview keeps its original colors in both modes.

When Android recreates the screen for a theme or language change, the microphone service keeps its connection and mute state. AirMic restores the open settings or scanner screen. Pairing remains in memory only, so if Android terminates the whole process, scan the pairing code again.

AirMic follows your phone’s preferred languages and falls back to English. It includes English, Simplified Chinese, Hindi, Spanish, Modern Standard Arabic, French, Bengali, Brazilian Portuguese, Russian, Urdu and Indonesian.

On Android 13 or later, open **Settings → Apps → AirMic → Language** to choose a language for AirMic alone. Some phones list this under **App languages**. On Android 8–12, change your phone’s preferred languages. The interface and microphone notification use the same language. Hardware product names and the original license texts stay unchanged.

Arabic and Urdu use a right-to-left layout. IP addresses and signed gain readings keep their left-to-right order. Changing languages preserves the saved input and gain settings.

## Connect a phone

1. Copy your built `AirMic.apk` to the phone, for example over USB. Open the APK to install it. If Android asks for permission to install from the Files app, grant it only to the app you use for this install, then turn it back off.
2. Connect your phone and PC to the same trusted private network. Start AirMic on Windows and display the pairing QR. Treat the pairing QR like a password.
3. On Android, open AirMic, tap **Scan pairing QR code**, grant camera access and frame the pairing code. If the receiver also shows an APK download QR, use the separate pairing code for this step.
4. Check the displayed IP address against the receiver. Tap **Start microphone**. Grant microphone permission. On Android 13 and later, notification permission lets you mute or stop from the notification shade. AirMic will also work with those controls hidden.
5. The phone meter shows the signal after phone gain. Adjust noise filters on the PC. On the phone, **Mute** continues capturing audio but sends silence, **Unmute** resumes sending audio, and **Stop** ends the stream and releases the mic. You can lock the screen while connected.

The app and notification share the same controls. If you tap the same **Mute** command twice before the button updates, the mic stays muted. AirMic ignores delayed controls from previous connections. A new session starts unmuted.

## Mic settings

AirMic remembers the input name, preset, gain and automatic level setting locally. **Mic settings** is available before pairing and while live. Changes take effect immediately. **Done** closes the dialog. Switching presets reopens the recorder and can briefly interrupt the audio. AirMic shows the input as connecting while it checks the route again. The PC connection and mute setting stay in place when the new route succeeds.

- **Hands-free** starts with automatic leveling up to +24 dB. Place the phone on a desk with the microphone openings clear. The speech input requests a wide pickup field for the phone mic on Android 10 and later. Actual pickup depends on the device.
- **Natural** requests unprocessed input if the phone reports support. It falls back to the speech input and then standard input. The live settings screen shows the input being used.
- **Standard** starts with the original microphone source and 0 dB gain. To let Android decide which device to use, choose **Android default** under Input.
- Each preset resets gain to its recommended starting point. With **Auto level** on, the slider limits the boost. With it off, set **Manual gain** from 0 to +30 dB. A peak limiter protects the boosted signal. The meter shows the phone output before PC processing. Aim for peaks around −12 to −6 dB. Turn down the boost if room noise is distracting.

### External microphones

Connect a microphone to the Android device, then tap **Mic settings → Input**. Open the list again after connecting new equipment. Select a wired headset, compatible USB audio input, or Bluetooth device with a call microphone. Enable calls in Android's Bluetooth settings for earbuds. Bluetooth playback alone does not provide a mic. Android 8–11 shows a generic Bluetooth headset option where the older SCO interface is supported. Android 12 and later list compatible communication devices. Headset mode can reduce playback quality on the phone.

**Phone mic** asks for the built-in mic. **Android default** permits automatic rerouting by Android. Bluetooth uses a headset audio source for all presets. On Android 8–11, AirMic requests 8 kHz mono headset audio and converts it to the 48 kHz stream format. This preserves timing but cannot restore high frequencies.

For an explicitly chosen external mic, AirMic sends silence until Android reports a matching route. It stops if the selected device is unavailable or it detects the loss of a confirmed route. Reconnect the mic, select the input again and tap **Start microphone**. A Bluetooth connection can take several seconds.

If two devices share a name, look for a temporary number such as `(#23)` in **Input**. Select the numbered device you want. Android can change the number after a reconnect, so you may need to select the mic again. AirMic saves the name and whether it was shared. If the app process restarts and the name was shared when you chose it, or it matches several devices now, select the input again before starting.

AirMic checks the route reported by Android once per audio block, so a change can occur between checks. If recording from the wrong mic would be sensitive, tap **Stop** before connecting or disconnecting hardware. Verify the input after restarting.

The app keeps pairing information only in memory. To reconnect after a disconnect, use **Start microphone** again. If the receiver restarts or the PC identity changes, scan the new QR first. If your phone kills the app in the background, check its battery management settings. Some Android devices pause recording during calls or when other apps request the mic.

## Privacy and troubleshooting

The camera only decodes pairing codes locally. Audio starts after the Start action and a successful PC identity and token check. No audio files are created by the phone. Android and the device vendor may apply microphone processing. AirMic uses MODIFY_AUDIO_SETTINGS to request a Bluetooth communication route. It does not scan for nearby Bluetooth devices or pair them.

If pairing fails, check camera access and make sure the complete QR is visible without glare. If the PC is unreachable, check that both devices are on the same LAN and that Windows allows the receiver on your private network. Guest Wi-Fi can isolate devices. A VPN on either device can also block local access. The phone accepts only decimal IPv4 addresses in the private ranges 10/8, 172.16/12 and 192.168/16.

## Testing and limitations

Follow [the build instructions](../BUILD.md) before running tests. Each check covers a different part of the audio path.

- [Host tests](test.ps1) exercise generated QR images, address validation, certificate pinning, authentication replies and synthetic PCM samples. They also check gain, peak limiting, silent and partial blocks, and conversion of legacy Bluetooth samples. The control tests simulate duplicate taps, delayed commands from earlier sessions, reordered inputs, missing devices and repeated device names.
- From this Android directory, run `python test/locales.py` with Python 3 to compare every translation with the English string IDs, format arguments, Java references and system language list. This checks resource coverage. To check layout and wording, switch languages on a device and inspect the pairing screen, input picker, gain settings and live notification.
- Run `python test/themes.py` to check text and meter color contrast in both palettes. On a device, switch themes while streaming, with **Mic settings** open and the microphone muted. Verify that the PC remains connected, the input and gain stay selected, and the phone continues sending silence until you unmute.
- [Receiver integration test](test/pc_test.py) runs the Windows receiver on loopback and compares ten PCM blocks byte for byte. Its Java client can retry QR decoding in aligned-image mode. The phone scanner instead requests another camera frame.
- An Android 15 emulator test of a development build covered an in-place upgrade, preset selection and gain persistence after a cold launch. It used no physical microphone. These checks do not establish sound quality, latency or compatibility with a particular phone or headset.

On a real phone, test camera focus and input selection. While streaming, lock the screen and confirm that the receiver continues getting audio. Mute from the notification, change presets and confirm that the receiver stays silent until you unmute. Stop and immediately restart, then check the selected input and Bluetooth audio again. Test each wired, USB and Bluetooth device you intend to use. In a private test session, disconnect an explicitly selected external mic and confirm that the stream stops. Phone power management, competing apps and vendor audio processing can change the result.

ZXing Core is used under the Apache License 2.0. See [the notices](NOTICES.txt) and [the license](ZXING-LICENSE.txt), also available in the app under **Open source licenses**.

## Wire format

The code contains five fields separated by vertical bars. They are the literal AirMic1, a private IPv4 address, a decimal TCP port, a lowercase SHA-256 digest of the server certificate in DER form, and a 32-character lowercase hex session password.

The phone pins that certificate before sending the ASCII password plus a single LF over TLS. The receiver replies with one ASCII byte. Y accepts, B means busy and N declines. After acceptance the phone sends 48,000 signed 16-bit little-endian mono PCM samples per second without framing. The receiver processes 480 samples every 10 ms. Closing the connection stops the stream.
