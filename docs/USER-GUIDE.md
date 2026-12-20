# AirMic Studio for Windows and Android

Use an Android 8+ phone as a live microphone on a Windows 11 x64 PC. AirMic runs on your network. No accounts, subscriptions or cloud audio services are involved.

The original application code, tests, translations and documentation were generated with OpenAI Codex under human direction. See the [project overview](../README.md) for testing limits and credits.

See the [Studio setup guide](STUDIO.md) and [quick start in 11 languages](STUDIO-START.md). The [translated installation guides](install/README.md) describe the previous apps. The Windows language menu includes an automatic option. On Android 13 and later, open Settings → Apps → AirMic Studio → Language. Device names and system prompts follow the operating system.

**No Python installation required.** The standalone Windows EXE includes its own Python 3.12 runtime, libraries and the signed Android APK. You only need to install Python separately to build or run the Windows app from source.

## Appearance

AirMic follows the app color mode on each device. On Windows 11 choose Settings → Personalization → Colors and change the default app mode. On Android use the system dark theme control in Display settings or Quick Settings. The phone and PC can use different themes.

## First connection

1. Close any earlier receiver. Join the same trusted network or use USB tethering. Open the Studio receiver and select the network shared with the phone.
2. Install the Studio APK alongside the original app. Transfer the APK by USB or choose **Get Android app** on a trusted network and scan the temporary download code in a camera app.
3. Click the four corners next to either QR, the code itself or **F11** to enlarge it. **Esc** closes the enlarged view. [Check which scanner to use](STUDIO.md#enlarge-either-qr-code). On the unpaired phone, tap the nearby PC. If its ID and six-digit code match both screens, tap **OK** and click **Allow** on Windows. You can also scan the new QR inside **AirMic Studio**, or choose **Find PC** on both screens. Verify the 12-character ID before entering the one-time PIN.
4. Tap **Start microphone** on the phone and allow microphone access. Notifications give you quick access to Mute and Stop. Repeating the same Mute action keeps the mic muted. Commands from an earlier connection expire. Each new session starts unmuted. Speak normally and check that the PC meter moves.
5. Check **Audio output**. Studio starts in stream-only mode. Choose a route for calls using the table below.

## Wi-Fi compression and quick controls

Use Studio 0.4.2 on Windows and 0.4.1 on Android. After an unmute, allow a moment for the phone to reopen the recorder. This prevents audio buffered during mute from playing when you resume. Older apps lack this coordination. To release the microphone, tap **Stop** on the phone.

In **Mic settings → Stream bit depth**, choose **PCM16** for calls, **PCM24** to keep more detail or **Float32** for full input precision. You can change this mid-call. Compared with Float32, PCM16 halves the uncompressed audio payload at the same channel count. It keeps the same 10 ms block length. Windows shows the active format and **Round trip** in milliseconds. **Packet loss** covers the last five seconds of Opus audio before recovery. A dash means the reading is unavailable. See [what the readings mean](STUDIO.md#stream-bit-depth-and-connection-readings).

Studio also includes a mono preference, an optional lower-data Wi-Fi mode and Android quick controls. See [Wi-Fi, mono and shortcuts](STUDIO.md#wi-fi-mono-and-shortcuts-in-studio-02) for setup and tradeoffs. If Opus cannot connect, check local network access for the Windows receiver. UDP normally uses port 48765 and may use a different local port if that one is unavailable. Switch Opus off to return to the TLS stream.

## Hands-free use and external mics

Studio starts at 0 dB with **Natural**. Leave **Mono input** off. After a preset or microphone change, speak for a moment while the phone checks the channels. Studio recognizes matching channels as mono and resumes stereo when an active signal differs. Windows keeps a two-channel output throughout. The live input precision on Android can differ from the selected stream depth. If the live label shows **Speech input (fallback)**, try **Standard** with **Mono input** off and compare the two channels again.

On the phone, tap **Mic settings**. For a phone on your desk, start with **Phone mic**, **Hands-free**, **Auto level** on and a **+24 dB** gain limit. Start the microphone and speak from where you sit. Watch the live peak meter and aim for −12 to −6 dB. If your voice is still too quiet, raise the limit up to +30 dB or turn Auto level off and try manual gain. Higher gain also brings up room noise. Start with Windows gain at 0 dB and the noise gate off.

Try **Natural** if the phone filters out distant speech. It asks for unprocessed audio where supported. **Standard** restores the original close-up source and 0 dB gain. Preset changes reset the gain settings. Your last choice is saved on the phone.

To use earbuds, connect them to **the phone**, enable Bluetooth calls, then tap **Mic settings → Input** and choose the headset. Wired headsets and USB mics also appear when Android exposes a recording input. Reopen the list after connecting. Choose **Android default** for automatic device switching. AirMic checks explicitly selected devices and stops if the selected microphone is lost. Select the input again to resume. Devices with identical names show a temporary number. When you reconnect one or reopen AirMic, you may need to pick the device again. Older Bluetooth headset modes may reduce audio quality. The speaker picker next to Windows echo cancellation controls only the PC playback reference.

## Calls, games and chat

Match the two selections below. Keep the call app’s **speaker** on your usual listening device. Speak and check the call app’s microphone meter as well as the two AirMic meters.

| Setup | AirMic on Windows → Audio output | Call app → Microphone |
| --- | --- | --- |
| Existing VB-CABLE | CABLE Input | CABLE Output |
| Private Studio build with USB helper | AirMic Studio USB mic | Line (AirMic Studio), sometimes numbered **Line (2- AirMic Studio)** |

### Private USB test

Use **Set up USB mic** on supported x64 PCs if the signed USB/IP client is missing. First stop any file transfers, as USB devices may reconnect. See [USB driver setup](DRIVER.md#reproduce-the-private-test). After a manual restart, open Studio and click **Use as USB mic** before opening the call app.

Windows can make AirMic the default microphone. If the call app still uses a previous input, select the input containing **AirMic** directly. [Check that input while muting and unmuting the phone](DRIVER.md#verify-the-phone-signal). If it is missing, check **Settings → System → Sound → Input**, click **Refresh** in AirMic and reopen the call app’s device list. The public 1.3 download has no USB option.

**Stop** on the phone releases the phone mic and leaves the Windows input silent. Closing the receiver or changing routes removes the input. After reopening AirMic, scan its new pairing code and recheck the call app’s microphone selection. See [driver setup and rollback](DRIVER.md).

### Using an existing virtual audio cable

If a compatible cable is already installed, you can still use it. Choose the playback end under **Audio output** and the recording end in your call app. Keep system sounds on headphones or speakers. Studio does not install a virtual cable.

If a newly connected device is missing, click **Refresh**. This keeps the pairing code and phone session. If the meters move in AirMic but the call is silent, check the selected input and **Settings → Privacy & security → Microphone → Let desktop apps access your microphone**.

For the public Windows 1.3 release, see its [original setup instructions](https://github.com/DramaLama25/AirMic/blob/v1.3.0/docs/USER-GUIDE.md#calls-games-and-chat).

## Open-source setup for OBS, VLC or FFmpeg

No virtual driver is needed for applications that accept a network media source. Click **Copy local stream URL**. In OBS Studio, add a Media Source, clear **Local File**, paste the URL in **Input**, and enter **wav** as the input format if needed. In VLC, use Open Network Stream. The stream is on this PC only. The address changes when AirMic reopens or you switch networks. AirMic clears its queue when you mute on the PC or disconnect the phone. A media player can still play audio it has already buffered. A URL will not appear in a standard Windows microphone picker.

## Echo cancellation

If people in a call hear their own voices coming back from your speakers, turn on **Echo cancellation** in the Windows app under **Voice filters**. This option starts off each time you launch AirMic. You can switch it on or off during a call. It uses 16-bit samples internally.

1. Keep the [output for your chosen route](#calls-games-and-chat) selected under **Audio output**. That is where your microphone signal goes.
2. Use the speaker menu **beside Echo cancellation** to choose the device playing the other person's voice. Leave **Default at start** if your call uses the usual Windows output. AirMic never changes the system speaker setting. If two outputs have identical names, give one a distinct name in Windows Sound settings and click **Refresh**. AirMic skips echo cancellation when it cannot identify a single matching speaker.
3. During playback, look at the bottom of AirMic for **Playback detected**. Give the filter a few seconds to adjust. **Waiting for playback** is expected during silence. If it stays there while you hear the call, check the selected speaker and use **Refresh** after switching devices.

This feature targets sound that travels from a PC speaker through the room to the phone. For a digital feedback loop, make sure your call app's speaker output is separate from the virtual cable. For echo coming from the other person's room, they need to use headphones or enable echo cancellation at their end.

With the toggle on and the phone connected, AirMic uses Windows loopback to analyze the selected playback mix, which can include other apps. It keeps short buffers in memory and does not save or transmit the reference as a separate audio track. PC mute pauses loopback. Phone mute sends silence and leaves the PC reference active. Turn off echo cancellation, disconnect, or close AirMic to stop loopback. Results depend on speaker volume, room acoustics, phone processing, and network delay.

## Voice controls

| Control | Suggested use |
| --- | --- |
| Noise reduction | On at launch. Studio selects DeepFilterNet when available. Choose RNNoise for less delay. Builds without the model start with RNNoise. You can turn noise reduction off here or in the phone’s live mic settings for music or room sound. |
| Low cut | On at launch. Reduces desk bumps and rumble below 90 Hz. Turn it off to preserve bass when recording music. |
| Noise gate | Off initially. Try −45 dB to quiet the gaps between phrases. Slide left if soft words disappear. Slide right if room noise keeps opening it. |
| Mic gain | Start at 0 dB. Aim for peaks near −12 to −6 dB. Reduce the gain if the meter turns red. |

The phone meter shows sound before PC processing. The PC meter shows the filtered signal. PC mute silences the outputs while audio still reaches the receiver. Phone mute sends silence. Tap **Stop** on the phone to release its microphone. Closing AirMic on Windows disconnects the session.

## Privacy and troubleshooting

- The camera reads codes locally. No recordings are saved by AirMic. Keep the pairing QR private. It contains a random access token and an exact TLS certificate fingerprint. Restarting the receiver invalidates the old code.
- The receiver uses TCP 48765 for encrypted audio and accepts one phone on the selected subnet. The optional APK download uses TCP 48766 for up to five minutes. It closes when you return to pairing. The separate WAV listener starts only after copying the URL and binds to 127.0.0.1. Programs with the URL on that PC can listen.
- If pairing times out, check your firewall, Wi-Fi guest isolation and VPN settings. Allow local network access in the VPN if necessary. Avoid public Wi-Fi. Do not forward ports on the router.
- When switching networks or reopening the receiver, scan the new code. If recording stops when the phone locks, check the phone's battery limits for AirMic. Move closer to the router if the audio breaks up.
- After changing sound devices, click **Refresh** in AirMic. If you selected stream-only mode, choose your microphone route manually. Refresh briefly pauses playback. AirMic does not set Windows defaults, but Windows may change them when a device appears or disappears. If system sounds reach the microphone, check that playback uses your headphones or speakers.
- If **Mic live** appears but the PC meter stays flat when you speak, check the phone's input meter and mute button. Try switching off RNNoise and the noise gate. If the PC meter moves, check the recording device and input level in Windows sound settings.
- To remove the apps, uninstall AirMic on Android and delete the Windows executable. To clear your language preference, delete %LOCALAPPDATA%\AirMic\language.txt. For a USB test PC, follow the [USB/IP rollback instructions](DRIVER.md#rollback).
