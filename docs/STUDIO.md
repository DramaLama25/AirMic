# AirMic Studio 0.4.3 for Windows and 0.4.1 for Android

Use your phone as a stereo microphone in Windows, or send a live audio stream to OBS. This experimental build needs **both Studio apps**. Your usual AirMic app can stay installed on Android. Use only one Windows receiver at a time.

**Private USB test.** The USB helper in this build still uses the shared [1209:0002 test ID](https://pid.codes/1209/0002/). Keep the USB-enabled EXE and helper private. The source is open under the [MIT license](../LICENSE). The current public AirMic downloads and translated installation site cover the earlier version.

[Quick start in 11 languages](STUDIO-START.md)

## Updating from an earlier Studio build

**Update Windows to 0.4.3. Keep Android on 0.4.1.** Close the old receiver, open the new EXE and pair again. The Windows update reduces brief gaps in the USB mic when sound arrives in bursts. It retains the fixes for minimized audio delivery and window restoration.

The Android 0.4.1 app reopens its recorder after a PC unmute to prevent queued sound from playing when you resume. Expect a short pause. If your APK predates 0.4.1, use the phone’s **Stop** button before a private conversation.

## First connection

1. Close the other Windows receiver and open **AirMic-Studio.exe**. Python is bundled. Use a trusted private network. The receiver starts in stream-only mode and does not play through your speakers.
2. If you need the Android app, choose **Get Android app** on Windows and scan the download QR with the phone’s regular camera on trusted Wi-Fi. Install **AirMic-Studio.apk** (0.4.1) on Android 8 or newer and click **Back to pairing**. You can also use **Save APK** and transfer the file by USB.
3. Put both devices on the same home network. Ethernet on the PC works too. For a wired connection, use a USB data cable, tap **Set up USB**, turn on Android USB tethering, then choose the new network in the Windows receiver. Tethering may use mobile data. Android USB debugging is unnecessary.
4. Tap the nearby PC shown in Studio. Check the entire 12-character PC ID and six-digit code on **both** screens. If they match, tap **OK** on Android, then **Allow** on Windows within 30 seconds. Decline any unexpected or mismatched request. You can also scan the pairing QR inside Studio.
5. On the phone tap **Start microphone** and allow microphone access. Check the phone meter and the format displayed while live. Pairing alone never starts a recording.
6. For calls, click **Use as USB mic** or choose **AirMic Studio USB mic** under **Audio output** on Windows. Select **Line (AirMic Studio)** in the call app. Windows can add a number such as **Line (2- AirMic Studio)** or make it the default input. Keep your usual speakers. If the route is missing, see [driver setup](DRIVER.md#reproduce-the-private-test). The prepared test PC already has USB/IP.
7. For OBS, VLC or FFmpeg you can instead use **Copy local stream URL** and open the URL as a network stream on the same PC. The address changes when the receiver reopens. An output named for headphones or speakers is monitoring only. Use headphones to avoid feedback.

The wired phone connection and the Windows USB mic are independent. Tethering carries network traffic over a cable. The virtual mic uses the USB/IP client on Windows even when the phone is on Wi-Fi. Studio leaves playback settings alone.

### Enlarge either QR code

Click the four-corner button next to the code, click the QR itself or press **F11**. Studio fills the receiver’s monitor. Click the enlarged QR or **Close**, or press **Esc** or **F11** to return. Expanding a code keeps the same link. The installer link lasts five minutes from the original click on **Get Android app**. When its timer runs out, the download closes and Studio returns to the pairing screen. Opening a new download requires another click. Use the regular phone camera for the installer and the scanner inside Studio for pairing. Keep the pairing QR private.

### When your PC doesn't appear

The unpaired Android home screen searches for up to 20 seconds each time you return to it. Local broadcast can be blocked on guest networks, hotspots, VPNs and some tethering connections. Scan the pairing QR instead. For a camera-free alternative, tap **Find PC** on both devices. Compare the entire 12-character ID before entering the eight-digit PIN. Each PIN works once, lasts up to 90 seconds and permits five attempts. To disable nearby requests, launch the receiver with `--no-nearby`. Manual QR and PIN remain available.

### Windows setup and delay

On a supported x64 PC without USBip, **Set up USB mic** offers to download [USBip 0.9.8.1](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1) from GitHub. Stop file transfers first. USB devices, including external drives, may reconnect. Studio verifies the download, then opens the vendor installer with administrator approval. Review the client components and any required Microsoft runtime. Restart Windows manually after installation, then reopen Studio. Use the local WAV stream to skip driver setup entirely. For an existing or incomplete installation, see [driver instructions](DRIVER.md#reproduce-the-private-test).

Keep the default buffering for calls. The USB mic starts with three 10 ms blocks. When a call opens while the phone is already streaming, it can use up to 100 ms of audio already waiting to cover irregular delivery. This can add some delay. A long interruption can still cause silence. Muting or disconnecting clears queued speech.

For experiments, launch `AirMic-Studio.exe --low-latency` and select the USB mic. The USB buffer starts with one 10 ms block, adding a block after each underrun up to three. A reset on mute or reconnect restores the short buffer. This option can cause more gaps on unstable connections. The flag alone does not attach a device. Total latency also includes Android capture, the network, Windows and the calling app.

## Wi-Fi, mono and shortcuts in Studio 0.2

- **Use less Wi-Fi data (Opus)** is in **Mic settings**. Stop the mic first, change the switch, then start again. Opus trades some detail for lower bandwidth. It keeps two channels and sends a second copy of the preceding frame to recover a single lost packet. At steady levels the encrypted UDP payload is about 276 kbit/s including recovery, roughly 91% less than uncompressed stereo Float32. IP and link overhead vary. If UDP fails, use the uncompressed setting. Studio does not fall back silently.
- **Mono input** requests one channel from Android and sends matching sound to both sides. Try this if one side of the phone sounds better in calls, or the stereo driver is unreliable. Leave it off for automatic detection. Bluetooth call audio remains mono.
- Tap **Setup help** for pairing and input guidance. The live notification includes elapsed time, mute and stop. Android 16 can promote it to a Live Update at the system’s discretion.
- To add the tile, edit Android Quick Settings and choose **AirMic Studio**. To add the widget, long-press an empty area of the home screen and choose **Widgets → AirMic Studio**. After pairing, allow the microphone and notifications. Use the tile to start, then tap it again to see mute and stop. The widget has direct controls. Start and unmute require an unlocked phone. When pairing or permissions have expired, open Studio to reconnect. The pairing secret stays in memory and expires if Android ends the process.
- Changing the PC network or reopening the receiver changes its identity. Pair again on the phone before starting. Closing a shortcut leaves an active recording running. Swiping the main app away stops it.

## Stream bit depth and connection readings

In **Mic settings**, leave **Use less Wi-Fi data (Opus)** off and scroll to **Stream bit depth**. You can switch during a call. The phone remembers the setting. Opus uses its own bitrate and disables the picker.

| Stream setting | Stereo payload | Mono payload | When to use it |
| --- | ---: | ---: | --- |
| Float32 (default) | 3.072 Mbit/s | 1.536 Mbit/s | Keep the sample precision delivered by the capture and gain stages. |
| PCM24 | 2.304 Mbit/s | 1.152 Mbit/s | Keep fine detail while saving 25% of the audio data. |
| PCM16 | 1.536 Mbit/s | 0.768 Mbit/s | Halve the audio data for calls. Very quiet sounds can round to zero. |

These figures exclude framing, encryption and network overhead. Studio omits a duplicate channel only when every pair of samples in a mono block matches. It sends both sides while checking and whenever they differ. Lower bit depths can ease congestion. Each live audio block still spans 10 ms, so a lower setting alone cannot guarantee less delay.

The footer on Windows shows the **stream** format. The input label on Android shows what Android delivered to Studio. Selecting PCM24 cannot restore detail missing from a 16-bit source.

- **Round trip** measures how long a small request takes to reach the phone and return on a separate encrypted connection. It includes the phone’s response time. Microphone capture, codec, filtering, playout and calling-app delays are outside that measurement.
- **Packet loss** shows missing Opus packets over the last five seconds, before recovery. Late packets that missed their place count as lost. Recovered sound can still play. The dash with **TCP** means the uncompressed connection handles retransmission internally. Studio cannot count those losses.
- During a long gap, Studio estimates the timing of the missing packets. A mute that interrupts an already encrypted packet can register as a single gap. A dash also appears while waiting for a fresh reading. An expired reading or a missing measurement connection never stops the audio.

## Choose a sound

| Use | Starting point |
| --- | --- |
| Stereo, instruments or ambience | Try **Natural** or **Standard** with **Mono input** off. Set manual gain to 0 dB and turn off **Noise reduction** and **Low cut**. Leave echo cancellation and noise gate off. Set your recording app to stereo at 48 kHz. |
| Talking from a desk | Try **Hands-free** with **Auto level**. Aim for peaks around −12 to −6 dB. If the room gets too loud, lower the boost or switch to manual gain. |
| Wired headset, USB mic or earbuds | Connect to Android, open **Mic settings → Input**, then select the device. Check the live route. Bluetooth headset microphones usually use a mono call profile. |
| Fans and keyboard noise | Keep **Noise reduction** on. Choose **DeepFilterNet** for speech or **RNNoise** for less delay. Both process the two channels separately on the PC. |
| Someone hears their own voice | Enable **Echo cancellation** and choose the speakers playing the call. **Default at start** keeps the speaker selected when cancellation starts. Reselect after changing devices. The echo processor uses 16-bit samples. |
| Desk vibrations or noise in pauses | Keep **Low cut** on for desk vibrations. Try the linked **Noise gate** for pauses. Lower the gate threshold if quiet words disappear. |

Studio starts with **Noise reduction** and **90 Hz Low cut** on. The Windows bundle selects DeepFilterNet3. Builds without the model use RNNoise. Echo cancellation and noise gate start off. You can change these settings during a call. Reconnecting the phone keeps your choices until you close the receiver. The menu shows RNNoise alongside DeepFilterNet while the model loads. An exclamation mark means RNNoise has taken over after an error or sustained delay. Switch noise reduction off and back on to retry. The model lets the end of a word play through a quiet pause. An explicit mute clears pending audio immediately. The model adds about 30 ms of delay in synthetic tests, on top of buffering and network latency. See [model and build notes](../experiments/denoise/README.md).

Phone mute keeps capture running and sends silence. PC mute silences receiver outputs while the phone still transmits. Both unmute actions reopen the recorder. **Stop** releases the phone mic. Choose stream-only or close Studio on Windows to disconnect the virtual input. To return to the original app, close Studio on both devices and pair the original apps again.

## What stereo and 32-bit mean

Android first tries stereo Float32, then stereo PCM16, mono Float32 and mono PCM16 on ordinary routes. A mono route feeds both channels. The live label describes the format Android delivers to the app. A phone can duplicate one mic across channels, resample, apply its own processing or convert lower-resolution samples to float. Bluetooth has a separate mono path. No software can reconstruct information missing at the source.

With **Mono input** off, Studio checks each microphone and preset as you use it. Speak while **Checking…** appears. About 200 ms of consecutive active, identical channels confirms mono. A difference in an active block restores stereo immediately. Silence alone never decides the mode. **Mono input** explicitly requests one channel and overrides detection. Windows keeps a two-channel endpoint so calls can continue through these changes.

On one phone with **Mono input** off, **Standard** delivered distinct samples in 1,392 of 1,400 Windows blocks. **Natural** with the speech fallback and **Hands-free** each produced identical channels in all 1,200 blocks checked per mode. These observations apply to that phone and route. Other models and external mics can behave differently. Distinct samples alone cannot prove that the phone uses two separate physical microphones.

The local WAV remains Float32 regardless of stream depth. The USB helper converts once to signed 32-bit PCM. The first Float32-only USB descriptor produced no recording input on the test PC. With PCM32, two shared Windows clients read stereo Float32 simultaneously and an exclusive client read native stereo PCM32. Windows or a calling app can still change format, apply effects or downmix voice to mono.

## What was checked

### Windows 0.4.3 with Android 0.4.1

We counted runs of at least 1 ms of digital zero on both channels of the Windows mic. Each build had two live checks of 65 and 70 seconds. No audio was saved. The sessions had different delivery delays, and digital silence alone cannot tell us whether speech was lost.

| Windows build | Gaps under 100 ms | Longer gaps | Total silence |
| --- | ---: | ---: | ---: |
| 0.4.2 | 13 totaling 280 ms | None | 280 ms |
| 0.4.3 | 6 totaling 90 ms | One of 800 ms | 890 ms |

During the 800 ms silence, delivery to both the noise filter and the USB helper paused for about 878 ms. Windows kept requesting frames on time. The 100 ms buffer cannot cover an interruption that long. The cause of the upstream pause is still unknown.

For a controlled comparison, we replayed all four sets of arrival times through both buffer implementations using a continuous synthetic signal. We simulated USB reads every 1, 4 and 8 ms, starting immediately or five seconds into each stream, and excluded the first half-second after opening. The updated buffer inserted 38–44% less silence across the four traces, depending on the read schedule. It held about 15–19 ms more audio on average. We did not measure end-to-end delay or assess how speech sounded.

The [USB buffer tests](../experiments/usb-mic/src/audio.rs) also cover repeated 80 ms bursts, overflow partway through a stereo block, opening a call mid-stream, mute and stale audio.

### Windows 0.4.2 with Android 0.4.1

- On the same Windows 11 PC, a phone streamed 48 kHz stereo PCM24 over Wi-Fi with DeepFilterNet and the 90 Hz low cut enabled. The receiver restored to its full layout twice at 250% display scaling. The phone stayed connected and the Windows input stayed selected.
- During the first minimize and restore cycle, the [frame count test](DRIVER.md#check-audio-delivery-while-minimized) measured 40.010 seconds of audio in 40.013 seconds. Two simultaneous readers using WASAPI and MME also kept pace. The second cycle delivered 45.000 seconds in 45.001 seconds.
- Frame counts include silence. An eight-second check during the first cycle contained 300 ms of all-zero blocks. The second cycle contained 70 ms in total, with some while the window was visible. These measurements do not identify the source of the silence or establish end-to-end delay.

### Studio 0.4.1

- The signed APK on an Android 15 emulator paired with an isolated Windows receiver. Live PCM16, PCM24 and Float32 changes, mute, resume and stop kept the same session until disconnect. The APK’s Opus test sent separate tones, swapped channels and exercised mute, loss reporting and round-trip readings. The Windows test used a loopback connection with no physical audio device. Emulator timings cannot predict your Wi-Fi delay.
- On a physical phone, switching from Float32 to PCM16 and then PCM24 kept the same connection. The Windows input received distinct stereo samples in each format, went silent during PC mute and resumed afterward. On this PC, minimizing the 0.4.1 receiver reduced delivery to about 72% of real time in two Windows clients. The window could also restore as a title bar.
- Automated checks cover missing and late Opus packets, short outages, stale readings, split PCM frames, quick mute cycles, mixed input routes and very quiet samples that round to zero.
- A Java client using the Android encoder and Windows receiver exchanged 4,800 synthetic stereo frames over encrypted loopback. Every unfiltered Float32 sample matched, including detail below a 16-bit step. The same test switched between mono and stereo at all three stream depths and verified a round-trip reading.

### Earlier Studio hardware checks

- On the Windows test PC, independent 1,000 Hz and 1,500 Hz signals stayed on the correct channels, including after a swap. Both shared clients and the exclusive client detected sub-16-bit tones. The exclusive test matched full 10 ms PCM32 blocks. Mute, digital silence and disconnect produced silence. Closing the helper removed the input and left all default audio roles unchanged.
- FFmpeg decoded the local WAV stream. The packaged EXE passed a separate test using its own pairing QR. A synthetic sender enabled the embedded DeepFilterNet worker through the phone controls, disabled it and reconnected. Both shared and exclusive capture passed again. In a separate phase the APK’s own native encoder sent synthetic Opus audio through this EXE into two simultaneous Windows recording clients. Both captured distinct tones before and after the channel swap. No physical microphone or speaker was used.
- The Android 15 emulator paired using a forwarded discovery announcement and PIN. Studio 0.3 also paired with a forwarded nearby reply, verified matching codes and dismissed a pending comparison on early PC decline. The broadcast path on a real phone network remains unverified. Separate tests verified the official driver download and its signature. Setup, cancellation and pending restart were simulated. The test PC already had the driver, so the new installer flow was not run live. An emulator-only test exercised the APK’s actual x86_64 Opus encoder over UDP with swapped tones, PC mute, resume and silence. Windows tests cover duplicate, reordered, missing and stale datagrams. The Android app also started and stopped a session from the Quick Settings tile. The notification timer was active. The home-screen widget passed start, mute, unmute and stop checks on Android 15. Android 16 notification promotion and ARM performance remain unverified. Host tests cover wrong PINs, cancellation, stale controls, unsupported formats and lost routes. The model and filter checks use synthetic input.

### Windows timing sample

The packaged 0.3 EXE received uncompressed synthetic audio locally with voice filters off. The test clock ran from sending each tone to the first recording callback containing it. Each Windows client detected all eight markers per run. A single short run in each mode gave these medians.

| USB buffering | Shared Float32, client 1 | Shared Float32, client 2 | Exclusive PCM32 |
| --- | ---: | ---: | ---: |
| Default | 11.6 ms | 11.6 ms | 15.2 ms |
| Experimental `--low-latency` | 29.7 ms | 29.7 ms | 15.6 ms |

The shorter starting reserve did **not** improve measured delay on the test PC. The two shared clients ran together. The exclusive client ran separately. These measurements include Windows client buffering and exclude the phone, Wi-Fi, speech filters and call software. Expect variation between runs and computers. The [hardware test](DRIVER.md#reproduce-the-private-test) uses a high-resolution clock. Earlier timings made with the coarse Windows tick counter have been discarded.

**Check your own inputs.** Place a sound near opposite ends in turn, then compare the left and right meters in a stereo recorder. Repeat with an external stereo mic if available. Check the active input, lock screen, mute and reconnect. Neither app can certify the physical converter's precision. Phone acoustics, real-network delay and dropouts remain unmeasured.

## Comparison and scope

[Micstream's site](https://micstream.io/) describes 48 kHz Float32 delivery to Windows and PC-side DeepFilterNet. Its [Android listing](https://play.google.com/store/apps/details?id=com.totech.phoneasmic) describes Opus, UDP and packet loss recovery. Studio implements the Android-to-Windows workflow independently. With the voice filters off and gain at 0 dB, the Float32 TLS stream preserves the phone’s samples exactly. The optional [Opus](https://opus-codec.org/) mode uses authenticated UDP with redundant frames. The two apps can use different buffering and loss-recovery strategies. No competitor code was used. Studio offers nearby discovery and guided setup of an existing signed USB/IP client. The input lasts while the USB route is selected. Micstream uses a dedicated driver. Studio has no direct comparison of phone-to-app latency, iOS app or Linux receiver.

See [the protocol](DESIGN.md), [build instructions](../BUILD.md) and [USB test and rollback](DRIVER.md). OpenAI Codex generated the implementation, tests, translations and documentation under the direction of [DramaLama25](https://github.com/DramaLama25). Third-party libraries and models retain their own licenses.
