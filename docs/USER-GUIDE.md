# AirMic for Windows · Android 1.2

Use an Android 8+ phone as a live microphone on a Windows 11 x64 PC. AirMic runs on your network. No accounts, subscriptions or cloud audio services are involved.

The original application code, tests, translations and documentation were generated with OpenAI Codex under human direction. See the [project overview](../README.md) for testing limits and credits.

For other languages see the [installation guides](install/README.md). Use the language menu at the top of the Windows app. To return to automatic selection, choose the Windows option. The phone follows Android. On Android 13 and later, open Settings → Apps → AirMic → Language to set a different language for the app. Operating system prompts and audio device names may appear in a different language.

**No Python installation required.** The standalone Windows EXE includes its own Python 3.12 runtime, libraries and the signed Android APK. You only need to install Python separately to build or run the Windows app from source.

## Appearance

AirMic follows the app color mode on each device. On Windows 11 choose Settings → Personalization → Colors and change the default app mode. On Android use the system dark theme control in Display settings or Quick Settings. The phone and PC can use different themes.

## First connection

1. Join the same trusted home network on both devices. Open one receiver. Use **AirMic.exe** for the public 1.3 release or **AirMic-USB-test.exe** on a [prepared 1.4-dev test PC](DRIVER.md#using-a-prepared-test-pc). If Windows asks about firewall access, allow it on **Private** networks only. Use the address for your home network. Both Windows builds are unsigned.
2. Install **AirMic.apk** on Android. USB file transfer is the safest way. Alternatively click **Get Android app** on the PC and scan the temporary download QR with the phone's normal camera. That download uses plain HTTP, so only use it on a trusted network. If your browser refuses the download, use USB. If Android asks, allow installs for the file manager you use, then revoke that permission after installation.
3. On the PC, click **Back to pairing** if the download code is still visible. Open **AirMic** on the phone and tap **Scan pairing QR code**. Allow camera access, scan the PC's pairing code and check the PC address. The download and pairing codes are different.
4. Tap **Start microphone** on the phone and allow microphone access. Notifications give you quick access to Mute and Stop. Speak normally and check that the PC meter moves.
5. Check **Audio output**. The public receiver selects a compatible virtual cable when available. The private **AirMic-USB-test.exe** starts with **AirMic USB mic** selected. If you run the USB build as **AirMic.exe**, choose **AirMic USB mic** manually each time. **Stream only** means Windows microphone apps receive no phone audio. **Monitor** means playback goes to a listening device. Choose headphones for monitoring and keep the volume low.

## Hands-free use and external mics

Use **Get Android app** in this Windows build and install the new APK over your previous build with the same signing key. Scan the pairing code again. Existing Windows audio drivers can stay installed.

On the phone, tap **Mic settings**. For a phone on your desk, start with **Phone mic**, **Hands-free**, **Auto level** on and a **+24 dB** gain limit. Start the microphone and speak from where you sit. Watch the live peak meter and aim for −12 to −6 dB. If your voice is still too quiet, raise the limit up to +30 dB or turn Auto level off and try manual gain. Higher gain also brings up room noise. Start with Windows gain at 0 dB and the noise gate off.

Try **Natural** if the phone filters out distant speech. It asks for unprocessed audio where supported. **Standard** restores the original close-up source and 0 dB gain. Preset changes reset the gain settings. Your last choice is saved on the phone.

To use earbuds, connect them to **the phone**, enable Bluetooth calls, then tap **Mic settings → Input** and choose the headset. Wired headsets and USB mics also appear when Android exposes a recording input. Reopen the list after connecting. Choose **Android default** for automatic device switching. AirMic checks explicitly selected devices and stops if the selected microphone is lost. Pick another input to resume. Older Bluetooth headset modes may reduce audio quality. The speaker picker next to Windows echo cancellation controls only the PC playback reference.

## Calls, games and chat

Match the two selections below. Keep the call app’s **speaker** on your usual listening device. Speak and check the call app’s microphone meter as well as the two AirMic meters.

| Setup | AirMic on Windows → Audio output | Call app → Microphone |
| --- | --- | --- |
| Public 1.3 with VAC Lite | Line 1 (Virtual Audio Cable) | Line 1 (Virtual Audio Cable) |
| Existing VB-CABLE | CABLE Input | CABLE Output |
| Private 1.4-dev with the USB helper | AirMic USB mic | Line (AirMic), sometimes numbered **Line (2- AirMic)** |

### Private USB test

On a prepared PC, skip the VAC installer. Open the receiver before the call app so Windows has time to add the input. The USB device exists on the PC. Keep using the Android 1.2 app over Wi-Fi. Hearing your own voice in headphones confirms monitoring. To check the microphone, watch the meter for the named Windows input.

Windows can make AirMic the default microphone. If the call app still uses Line 1, select the input containing **AirMic** directly. [Check that input while muting and unmuting the phone](DRIVER.md#verify-the-phone-signal). If it is missing, check **Settings → System → Sound → Input**, click **Refresh** in AirMic and reopen the call app’s device list. The public 1.3 download has no USB option.

**Stop** on the phone releases the phone mic and leaves the Windows input silent. Closing the receiver or changing routes removes the input. After reopening AirMic, scan its new pairing code and recheck the call app’s microphone selection. See [driver setup and rollback](DRIVER.md).

### Virtual audio cable

Apps that require a Windows microphone need a recording device. AirMic can feed a virtual audio cable that you already use. The optional **Set up Windows mic** button starts the independent VAC Lite 4.71 installer after confirmation. The driver is proprietary and free for private home use unrelated to income. See [the author's comparison and license](https://vac.muzychenko.net/en/download.htm). Its Lite edition has a one-client limit. AirMic itself is MIT-licensed.

1. Click **Set up Windows mic** if needed, review the driver terms and approve the Windows prompt if you agree. AirMic checks the SHA-256 of the original vac471lite.zip beside it. If absent, it downloads that same release from the vendor. Follow the installer and restart Windows if requested.
2. AirMic checks for newly installed devices every two seconds while waiting for a cable. If **Line 1 (Virtual Audio Cable)** is missing under **Audio output**, click **Refresh** and select it. Refresh keeps the phone connection and pairing code intact. The status should change to **Mic live** once the phone is streaming to a cable.
3. In Discord, a game or another call app, set the **microphone** to **Line 1 (Virtual Audio Cable)**. Keep your usual headphones or speakers selected for listening. Check Windows playback defaults if the installer changed them.
4. Use the call app's microphone test. If its meter stays flat, close other apps using the cable and check Windows Settings → Privacy & security → Microphone → Let desktop apps access your microphone.

Avoid sending PC system sounds into the cable.

## Open-source setup for OBS, VLC or FFmpeg

No virtual driver is needed for applications that accept a network media source. Click **Copy local stream URL**. In OBS Studio, add a Media Source, clear **Local File**, paste the URL in **Input**, and enter **wav** as the input format if needed. In VLC, use Open Network Stream. The stream is on this PC only. The address changes when AirMic reopens or you switch networks. Media players can introduce buffering. A URL will not appear in a standard Windows microphone picker.

## Echo cancellation

If people in a call hear their own voices coming back from your speakers, turn on **Echo cancellation** in the Windows app under **Voice filters**. This option starts off each time you launch AirMic. You can switch it on or off during a call. No Android update is needed.

1. Keep the [output for your chosen route](#calls-games-and-chat) selected under **Audio output**. That is where your microphone signal goes.
2. Use the speaker menu **beside Echo cancellation** to choose the device playing the other person's voice. Leave **Windows default** if your call uses the usual Windows output. AirMic never changes the system speaker setting.
3. During playback, look at the bottom of AirMic for **Playback detected**. Give the filter a few seconds to adjust. **Waiting for playback** is expected during silence. If it stays there while you hear the call, check the selected speaker and use **Refresh** after switching devices.

This feature targets sound that travels from a PC speaker through the room to the phone. For a digital feedback loop, make sure your call app's speaker output is separate from the virtual cable. For echo coming from the other person's room, they need to use headphones or enable echo cancellation at their end.

With the toggle on and the phone connected, AirMic uses Windows loopback to analyze the selected playback mix, which can include other apps. It keeps short buffers in memory and does not save or transmit the reference as a separate audio track. PC mute pauses loopback. Phone mute sends silence and leaves the PC reference active. Turn off echo cancellation, disconnect, or close AirMic to stop loopback. Results depend on speaker volume, room acoustics, phone processing, and network delay.

## Voice controls

| Control | Suggested use |
| --- | --- |
| RNNoise suppression | Enabled initially. Reduces steady background sounds such as fans. Turn it off when recording music or if your voice sounds processed. |
| Low cut | Enabled initially. Rolls off low frequencies below 90 Hz to reduce desk bumps and rumble. |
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
- To remove the apps, uninstall AirMic on Android and delete the Windows executable. To clear your language preference, delete %LOCALAPPDATA%\AirMic\language.txt. If you installed VAC Lite, remove it separately through Windows Installed apps. For a USB test PC, follow the [USB/IP rollback instructions](DRIVER.md#rollback).
