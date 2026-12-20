# AirMic Studio USB microphone for Windows

**Private hardware test, Windows 11 x64.** Use the [Studio setup guide](STUDIO.md) for Wi-Fi, Android USB tethering, stereo and the driver-free local stream. The Studio receiver and APK must be used together.

> The USB helper uses [pid.codes 1209:0002](https://pid.codes/1209/0002/), a shared test identifier. This VID/PID is not unique. It is for private testing only. Do not redistribute a device or helper binary using it. The [AirMic registration request](https://github.com/pidcodes/pidcodes.github.com/pull/1473) proposes `1209:A14C`. Keep using the test ID for private builds until the registry confirms an assignment.

## Using a prepared test PC

1. Close other AirMic receivers. Start the private Windows build and click **Use as USB mic** or choose **AirMic Studio USB mic** under **Audio output**. The optional `--usb-mic` flag selects this route at startup. The filename has no effect.
2. On Android, tap the nearby PC, compare both the ID and the six-digit code and approve on the phone and PC. You can also scan the pairing QR inside Studio or use **Find PC** on both devices. Tap **Start microphone**. The phone connects over the selected private network.
3. In Windows Sound or a call app's microphone picker, look for **Line (AirMic Studio)**. It may have a number, such as **Line (2- AirMic Studio)**. Keep the speaker output on the device you normally use. Only the USB capture device is added. Windows may automatically make it the default recording device.
4. To stop the virtual device, choose another route or close the receiver. The Android Stop control stops the incoming audio. The Windows input stays open and sends silence while the USB route remains selected. If attachment fails, check the driver, close duplicate sessions and choose **Refresh**.

### Verify the phone signal

With **AirMic Studio USB mic** selected, open **Settings → System → Sound → Input** and select **Line (AirMic Studio)** or its numbered equivalent. Speak into the phone and watch that specific input meter. Mute the phone and keep speaking. The meter should go quiet and respond again after you unmute. Repeat with the same input selected by name in your call app. Check that the selected input stays present throughout the test.

The phone can stay connected while you change outputs. If the USB input disappears, recheck **Audio output** in AirMic. Selecting **Line 1 (Virtual Audio Cable)** sends audio through the existing cable and removes the USB input. If **AirMic Studio USB mic** is still selected, check the status in AirMic. Open **Details** if available. A missing or invalid `READY` response means the helper did not confirm that Windows attached the device. A timeout while sending audio means the helper stopped accepting audio. Close duplicate receivers, check that the USB/IP client is installed and click **Refresh** to retry.

### Why the device is called Line

A virtual cable gives AirMic a playback endpoint to write to and a recording endpoint a call app can read. A new cable playback endpoint can accidentally collect other system sounds. This alternative exports just a recording interface.

In the earlier mono experiment, a USB microphone terminal produced a correct exclusive recording but nearly silent test tones in Windows shared mode. The device had Windows voice processing enabled. Studio retains an ordinary USB Audio Class 2 **line input** terminal (0x0603), appropriate for its already processed feed. Both shared clients then received the mono signal without changing other devices or global enhancements.

## What runs locally

- [usb_mic.py](../pc/usb_mic.py) waits for the helper handshake `READY <port> F32LE2/2` and [Windows recording metadata](../pc/endpoint.py). A USB control request alone cannot establish that Windows exposed the input. Only an actual recording test can confirm that audio arrives.
- The anonymous pipe carries a one-byte command followed by 3,840 bytes. `F` supplies 10 ms of Float32 stereo, including ordinary pauses. `R` with a zero payload flushes queued speech on mute or disconnect. The Python worker keeps at most six blocks and discards stale frames.
- The USB helper normally starts with 30 ms of audio and holds at most 100 ms. When a burst fills the queue it discards only the oldest excess stereo frames. The previous overflow rule could discard 60 ms at once. When a Windows reader opens after an idle period, the helper uses recent arrival gaps to choose how much queued audio to keep. It never waits for the full 100 ms. The optional low-latency mode has a 40 ms cap. Both modes clear old audio on reset or when the feed stalls for more than 100 ms.
- The [Rust helper](../experiments/usb-mic/src/main.rs) maps normalized samples to signed 32-bit PCM at 48 kHz, with saturation at full scale. A bounded buffer handles jitter and inserts silence during starvation. [usbip-audio](https://github.com/network-audio/usbip-audio/tree/58032ab0664ffec1d0c178f40a3a69359c21f597) serves a capture-only device on a temporary 127.0.0.1 port.
- The [connection guard](../experiments/usb-mic/src/guard.rs) requires the only connected client during enumeration to be Windows System. It accepts capture requests only from that connection’s request thread. This depends on the pinned library’s threading model. Audit it again before changing dependencies. This check is not a complete security boundary against local administrators or denial of service.
- The [usbip-win2 client](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1) attaches once, without persistence. Windows loads [usbaudio2.sys](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/usb-2-0-audio-drivers). Applications with Windows recording access can use that input. The USB/IP listener is local to this PC. Only the phone's authenticated AirMic protocol crosses the LAN.
- Closing the pipe stops the helper and removes its export. It never issues a global detach or detaches a potentially reused port. The installed USB/IP driver remains available to other applications.

## Reproduce the private test

Use an isolated Windows 11 x64 test machine where possible. Record all default devices and create a restore point first. The installation requires administrator approval. **USB 3.0 root hubs restart during setup**, so finish disk transfers and pause work involving USB peripherals. See the [upstream instructions](https://github.com/vadimgrn/usbip-win2/tree/v.0.9.8.1#install-usbip). Keep Secure Boot, memory integrity and signature enforcement enabled.

If the packaged helper is present on a supported Windows x64 PC without USBip, click **Set up USB mic**. Only after confirmation does [the setup worker](../pc/input_setup.py) download the official 0.9.8.1 x64 client from GitHub. It checks the size, SHA-256, valid Windows signature and signer certificate thumbprint before starting the interactive administrator-approved vendor wizard. The installer remains separate. It can install the required Microsoft C++ runtime. Studio requests no automatic reboot and prevents USB attachment for the rest of that session. Restart Windows manually before reopening Studio. The wizard installs system drivers and a detach-on-reboot task. If you already have a partial or older install, review it manually before changing anything.

For manual setup use the official x64 0.9.8.1 installer, with just main files and the client. Verify its Windows signature and release SHA-256 `38cad6d4432b52d5bb9409d9ad03b72fdffc4ada4cd3a48fbeca1a2752a8518a`. Verify the installed USBip host controller and driver signatures. Complete a restart if Windows requests one. Never install a test certificate or use a driver testing mode. Do not replace an existing USB/IP installation without reviewing its other users.

Start with [BUILD.md](../BUILD.md), including the matching Android APK and Python dependencies. Use Rust 1.88+ with the Windows x64 MSVC toolchain. Run the following in the same PowerShell session from the repository root. Cargo fetches dependencies on the first run.

~~~powershell
$manifest = 'experiments/usb-mic/Cargo.toml'
cargo test --locked --manifest-path $manifest
cargo build --release --locked --manifest-path $manifest
$helper = (Resolve-Path .\experiments\usb-mic\target\release\airmic-usb.exe).Path
.\pc\build.ps1 -Python $python -Apk $apk -UsbHelper $helper
& $python .\pc\test_usb_mic.py
~~~

If you use a custom Cargo target directory, point `$helper` at that directory's release binary. The software tests do not create a Windows device. The separate opt-in hardware test below briefly adds the device and sends synthetic tones. Close all other AirMic sessions first. The new input may become the Windows default, so close calls and other recording programs.

~~~powershell
& $python .\pc\test_usb_hardware.py $helper --exclusive
~~~

Append `--measure-delay` to time synthetic markers from the local TLS send to Windows capture callbacks. The measurement includes client buffering and excludes physical phone, network transit and call software. Append `--low-latency` to test the optional adaptive USB reserve. With both flags the hardware harness tests the fast mode and reports its timing. [Studio usage notes](STUDIO.md#windows-setup-and-delay) cover the corresponding app option.

The test opens only the explicitly named Studio input. It requires two simultaneous shared clients. The optional `--exclusive` step also checks native PCM32. No test recording is written to disk. Check that the input disappears afterward. Run the EXE separately for the [live phone check](#verify-the-phone-signal).

## Check audio delivery while minimized

The USB server requests a 1 ms timer for its audio transfers. Windows 11 can ignore that request when the receiver is hidden. Starting with Windows Studio 0.4.2, the USB helper asks Windows to [honor its timer request](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation) for the lifetime of the helper. This can increase power use while the USB input is attached. It leaves the system power plan alone. Older systems that reject this option continue with their normal timer behavior.

With the receiver running in USB mic mode, start the phone mic and run `python pc/test_usb_hardware.py --live-cadence 40`. Keep the receiver visible for the first 10 seconds, minimize it for 20 seconds, then restore it for the last 10. Check that the full controls return. Repeat with another window covering the receiver.

This mode opens only the existing AirMic Studio input and counts frames without saving audio. Expect about 48,000 stereo frames each second throughout the check. Check the level and channel separation separately. A device can supply silence at the correct rate.

## Results and limitations

A Float32-only USB descriptor enumerated on the test PC but failed to produce a Windows recording input. The 0.2 and 0.3 packaged builds passed Opus from the x86_64 Android emulator through two Windows capture clients. The PCM32 build passed shared Float32 and exclusive PCM32 capture, including channel separation, swapped tones, sub-16-bit levels, mute, resume, digital silence, disconnect and removal. See [test results](STUDIO.md#what-was-checked). Earlier live mono results do not establish native stereo or high-resolution capture on any Android phone.

## Before publishing the USB build

1. Confirm the [registry entry](https://github.com/pidcodes/pidcodes.github.com/tree/master/1209) identifies AirMic and DramaLama25. Check the assigned number against the merged request. A pending pull request or a successful CI check does not allocate an ID.
2. Update the USB descriptor, lab serial, process lock and test-only notices in [the helper](../experiments/usb-mic/src/main.rs). Set the receiver version, update the setup guides and review the [release checklist](../CONTRIBUTING.md#before-a-release).
3. Rebuild the helper and Windows receiver from a clean checkout. Compare the embedded helper and APK with the intended files byte for byte. Verify the APK signing certificate and retain third-party notices. Keep the USB/IP installer separate.
4. Repeat the shared capture test and [live phone check](#verify-the-phone-signal) using the release build. Verify the assigned hardware ID in Device Manager and check the same input after a restart. Test switching back to a cable and confirm the speaker selection.
5. Generate checksums from the final downloads. Review the release notes, assets and source commit before publishing. Never upload the private test executable.

## Rollback

Close the test receiver and check the Windows recording defaults. Select another microphone in your call app. If you have an existing virtual cable, select the playback end in AirMic and the recording end in the call app. OBS and VLC can use the local WAV stream instead. To remove the USB/IP software completely, first ensure no other program relies on it. Use Windows **Settings → Apps → Installed apps → USBip** and the vendor's uninstaller. Allow time for USB devices to reconnect and restart Windows when convenient if requested. Never delete driver files manually.
