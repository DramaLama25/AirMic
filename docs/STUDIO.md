# AirMic Studio 0.2 for Android and Windows

Use your phone as a stereo microphone in Windows, or send a live audio stream to OBS. This experimental build needs **both Studio apps**. Your usual AirMic app can stay installed on Android. Use only one Windows receiver at a time.

**Private USB test.** The USB helper in this build still uses the shared [1209:0002 test ID](https://pid.codes/1209/0002/). Keep the USB-enabled EXE and helper private. The source is open under the [MIT license](../LICENSE). The current public AirMic downloads and translated installation site cover the earlier version.

## First connection

1. Close the other Windows receiver and open **AirMic-Studio.exe**. Python is bundled. Use a trusted private network. The receiver starts in stream-only mode and does not play through your speakers.
2. Install **AirMic-Studio.apk** on Android 8 or newer. You can also use **Save APK** in the receiver and transfer the file by USB. Confirm that the app title says **AirMic Studio**.
3. Put both devices on the same home network. Ethernet on the PC works too. For a wired connection, use a USB data cable, tap **Set up USB**, turn on Android USB tethering, then choose the new network in the Windows receiver. Tethering may use mobile data. Android USB debugging is unnecessary.
4. Either scan the receiver's pairing QR inside Studio or tap **Find PC** on both devices. Compare the entire 12-character ID before entering the eight-digit PIN. A PIN works once, lasts up to 90 seconds and allows five attempts. Search again if the list times out. The QR works on networks that block broadcasts.
5. On the phone tap **Start microphone** and allow microphone access. Check the phone meter and the format displayed while live. Pairing alone never starts a recording.
6. For calls, choose **AirMic Studio USB mic** under **Audio output** on Windows. Select **Line (AirMic Studio)** in the call app. Windows can add a number such as **Line (2- AirMic Studio)** or make it the default input. Keep your usual speakers. If the route is missing, see [driver setup](DRIVER.md#reproduce-the-private-test). The prepared test PC already has USB/IP.
7. For OBS, VLC or FFmpeg you can instead use **Copy local stream URL** and open the URL as a network stream on the same PC. The address changes when the receiver reopens. An output named for headphones or speakers is monitoring only. Use headphones to avoid feedback.

The wired phone connection and the Windows USB mic are independent. Tethering carries network traffic over a cable. The virtual mic uses the USB/IP client on Windows even when the phone is on Wi-Fi. Studio does not install drivers or change playback settings.

## Wi-Fi, mono and shortcuts in Studio 0.2

- **Use less Wi-Fi data (Opus)** is in **Mic settings**. Stop the mic first, change the switch, then start again. Opus trades some detail for lower bandwidth. It keeps two channels and sends a second copy of the preceding frame to recover a single lost packet. At steady levels the encrypted UDP payload is about 276 kbit/s including recovery, roughly 91% less than uncompressed audio. IP and link overhead vary. If UDP fails, use the uncompressed setting. Studio does not fall back silently.
- **Mono input** requests one channel from Android and sends matching sound to both sides. Try this if one side of the phone sounds better in calls, or the stereo driver is unreliable. Turn it off to try stereo again. Bluetooth call audio remains mono.
- Tap **Setup help** for pairing and input guidance. The live notification includes elapsed time, mute and stop. Android 16 can promote it to a Live Update at the system’s discretion.
- To add the tile, edit Android Quick Settings and choose **AirMic Studio**. To add the widget, long-press an empty area of the home screen and choose **Widgets → AirMic Studio**. After pairing, allow the microphone and notifications. Use the tile to start, then tap it again to see mute and stop. The widget has direct controls. Start and unmute require an unlocked phone. When pairing or permissions have expired, open Studio to reconnect. The pairing secret stays in memory and expires if Android ends the process.
- Changing the PC network or reopening the receiver changes its identity. Pair again on the phone before starting. Closing a shortcut leaves an active recording running. Swiping the main app away stops it.

## Choose a sound

| Use | Starting point |
| --- | --- |
| Stereo, instruments or ambience | Select **Natural**, set manual gain to 0 dB and turn off all Windows filters. These are the Studio defaults. Set your recording app to stereo at 48 kHz. |
| Talking from a desk | Try **Hands-free** with **Auto level**. Aim for peaks around −12 to −6 dB. If the room gets too loud, lower the boost or switch to manual gain. |
| Wired headset, USB mic or earbuds | Connect to Android, open **Mic settings → Input**, then select the device. Check the live route. Bluetooth headset microphones usually use a mono call profile. |
| Fans and keyboard noise | Turn on **Noise reduction** from Windows or from the phone's live mic settings. Choose **DeepFilterNet** for speech or **RNNoise** for less delay. Both process the two channels separately on the PC. |
| Someone hears their own voice | Enable **Echo cancellation** and choose the speakers playing the call. **Default at start** keeps the speaker selected when cancellation starts. Reselect after changing devices. The echo processor uses 16-bit samples. |
| Desk vibrations or noise in pauses | Try **Low cut** or the linked **Noise gate**. Lower the gate threshold if quiet words disappear. |

The Studio bundle preselects DeepFilterNet3. Noise reduction starts off. The menu shows RNNoise alongside DeepFilterNet while the model loads. An exclamation mark means RNNoise has taken over after an error or sustained delay. Switch noise reduction off and back on to retry. The model adds about 30 ms of delay in synthetic tests, on top of buffering and network latency. See [model and build notes](../experiments/denoise/README.md).

Phone mute keeps capture running and sends silence. PC mute silences receiver outputs while the phone still transmits. **Stop** releases the phone mic. Choose stream-only or close Studio on Windows to disconnect the virtual input. To return to the original app, close Studio on both devices and pair the original apps again.

## What stereo and 32-bit mean

Android first tries stereo Float32, then stereo PCM16, mono Float32 and mono PCM16 on ordinary routes. A mono route feeds both channels. The live label describes the format Android delivers to the app. A phone can duplicate one mic across channels, resample, apply its own processing or convert lower-resolution samples to float. Bluetooth has a separate mono path. No software can reconstruct information missing at the source.

In its default mode Studio sends 480 frames of interleaved Float32 every 10 ms over pinned TLS. That uses about **3.07 Mbit/s** before overhead. The local WAV is also Float32. The USB helper converts once to signed 32-bit PCM. The first Float32-only USB descriptor produced no recording input on the test PC. With PCM32, two shared Windows clients read stereo Float32 simultaneously and an exclusive client read native stereo PCM32. Windows or a calling app can still change format, apply effects or downmix voice to mono.

## What was checked

- A Java client using the Android encoder and Windows receiver exchanged 4,800 synthetic stereo frames over encrypted loopback. Every unfiltered sample matched, including detail below a 16-bit step. FFmpeg decoded the local WAV stream.
- On the Windows test PC, independent 1,000 Hz and 1,500 Hz signals stayed on the correct channels, including after a swap. Both shared clients and the exclusive client detected sub-16-bit tones. The exclusive test matched full 10 ms PCM32 blocks. Mute, digital silence and disconnect produced silence. Closing the helper removed the input and left all default audio roles unchanged.
- The packaged EXE passed a separate test using its own pairing QR. A synthetic sender enabled the embedded DeepFilterNet worker through the phone controls, disabled it and reconnected. Both shared and exclusive capture passed again. In a separate phase the APK’s own native encoder sent synthetic Opus audio through this EXE into two simultaneous Windows recording clients. Both captured distinct tones before and after the channel swap. No physical microphone or speaker was used.
- The Android 15 emulator paired using a forwarded discovery announcement and PIN. An emulator-only test exercised the APK’s actual x86_64 Opus encoder over UDP with swapped tones, PC mute, resume and silence. Windows tests cover duplicate, reordered, missing and stale datagrams. The Android app also started and stopped a session from the Quick Settings tile. The notification timer was active. The home-screen widget passed start, mute, unmute and stop checks on Android 15. Android 16 notification promotion and ARM performance remain unverified. Host tests cover wrong PINs, cancellation, stale controls, unsupported formats and lost routes. The model and filter checks use synthetic input.

**Still to check on your phone.** Place a sound near opposite ends in turn, then compare the left and right meters in a stereo recorder. Repeat with an external stereo mic if available. Check the active input, lock screen, mute and reconnect. Neither app can certify the physical converter's precision. Phone acoustics, real-network delay and dropouts remain unmeasured.

## Comparison and scope

[Micstream's site](https://micstream.io/) describes 48 kHz Float32 delivery to Windows and PC-side DeepFilterNet. Its [Android listing](https://play.google.com/store/apps/details?id=com.totech.phoneasmic) describes Opus, UDP and packet loss recovery. Studio implements the Android-to-Windows workflow independently. Its default TLS stream preserves unfiltered samples exactly. The optional [Opus](https://opus-codec.org/) mode uses authenticated UDP with redundant frames. The two apps can use different buffering and loss-recovery strategies. No competitor code was used. Studio has opt-in discovery, a separately installed USB/IP client and a temporary recording input. There is no matching one-click signed driver installer, iOS app, Linux client or verified latency comparison.

See [the protocol](DESIGN.md), [build instructions](../BUILD.md) and [USB test and rollback](DRIVER.md). OpenAI Codex generated the implementation, tests, translations and documentation under the direction of [DramaLama25](https://github.com/DramaLama25). Third-party libraries and models retain their own licenses.
