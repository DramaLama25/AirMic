# AirMic USB microphone for Windows

**Private hardware test, Windows 1.4-dev.** Windows received both synthetic audio and a live Android signal through the USB input on one Windows 11 x64 PC. The public 1.3 download still uses a virtual cable for the Windows mic picker. If the destination accepts a live WAV URL, the [local stream](USER-GUIDE.md#open-source-setup-for-obs-vlc-or-ffmpeg) works without a virtual driver.

> The USB helper uses [pid.codes 1209:0002](https://pid.codes/1209/0002/), a shared test identifier. This VID/PID is not unique. It is for private testing only. Do not redistribute a device or helper binary using it. The [AirMic registration request](https://github.com/pidcodes/pidcodes.github.com/pull/1473) proposes `1209:A14C`. The request is pending. Keep using the test ID for private builds until the registry confirms an assignment.

## Using a prepared test PC

1. Close any other copy of AirMic on the PC. Start **AirMic-USB-test.exe**. A build containing the helper also offers **AirMic USB mic** under **Audio output**. The private file name or the `--usb-mic` flag selects that route on launch. If you start the same build as **AirMic.exe** with no flag, it can select an existing cable instead. Check the output each time you open it.
2. On Android, scan the pairing QR inside AirMic and tap **Start microphone**. The phone still connects over your private network. No physical USB cable is needed. The 1.2 APK works unchanged.
3. In Windows Sound or a call app's microphone picker, look for **Line (AirMic)**. It may have a number, such as **Line (2- AirMic)**. Keep the speaker output on the device you normally use. Only the USB capture device is added. Windows may automatically make it the default recording device.
4. To stop the virtual device, choose another route or close the receiver. The Android Stop control stops the incoming audio. The Windows input stays open and sends silence while the USB route remains selected. If attachment fails, check the driver, close duplicate sessions and choose **Refresh**.

### Verify the phone signal

With **AirMic USB mic** selected, open **Settings → System → Sound → Input** and select **Line (AirMic)** or its numbered equivalent. Speak into the phone and watch that specific input meter. Mute the phone and keep speaking. The meter should go quiet and respond again after you unmute. Repeat with the same input selected by name in your call app. Check that the selected input stays present throughout the test.

The phone can stay connected while you change outputs. If the USB input disappears, recheck **Audio output** in AirMic. Selecting **Line 1 (Virtual Audio Cable)** sends audio through the existing cable and removes the USB input. If **AirMic USB mic** is still selected, check the status in AirMic. Open **Details** if available. A missing or invalid `READY` response means the helper did not confirm that Windows attached the device. A timeout while sending audio means the helper stopped accepting audio. Close duplicate receivers, check that the USB/IP client is installed and click **Refresh** to retry.

### Why the device is called Line

A virtual cable gives AirMic a playback endpoint to write to and a recording endpoint a call app can read. A new cable playback endpoint can accidentally collect other system sounds. This alternative exports just a recording interface.

On the test PC a USB microphone terminal produced a correct exclusive recording but nearly silent test tones in Windows shared mode. The device had Windows voice processing enabled. AirMic now declares an ordinary USB Audio Class 2 **line input** terminal (0x0603), appropriate for its already processed feed. Both shared clients then received the mono signal without changing other devices or global enhancements.

## What runs locally

- [usb_mic.py](../pc/usb_mic.py) queues post-filter mono PCM16 in 10 ms blocks. A worker feeds an anonymous child pipe so a stalled helper cannot block the phone or WAV output. Mute and disconnect invalidate queued speech. The PC never falls back to playing sound through a speaker on USB failure.
- The [Rust helper](../experiments/usb-mic/src/main.rs) maps PCM16 into 32-bit slots with 24 significant bits at 48 kHz. A bounded buffer handles jitter and inserts silence during starvation. [usbip-audio](https://github.com/network-audio/usbip-audio/tree/58032ab0664ffec1d0c178f40a3a69359c21f597) serves a capture-only device on a temporary 127.0.0.1 port.
- The [connection guard](../experiments/usb-mic/src/guard.rs) requires the only connected client during enumeration to be Windows System. It accepts capture requests only from that connection’s request thread. This depends on the pinned library’s threading model. Audit it again before changing dependencies. This check is not a complete security boundary against local administrators or denial of service.
- The [usbip-win2 client](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1) attaches once, without persistence. Windows loads [usbaudio2.sys](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/usb-2-0-audio-drivers). Applications with Windows recording access can use that input. The USB/IP listener is local to this PC. Only the phone's authenticated AirMic protocol crosses the LAN.
- Closing the pipe stops the helper and removes its export. It never issues a global detach or detaches a potentially reused port. The installed USB/IP driver remains available to other applications.

## Reproduce the private test

Use an isolated Windows 11 x64 test machine where possible. Record all default devices and create a restore point first. The installation requires administrator approval. **USB 3.0 root hubs restart during setup**, so finish disk transfers and pause work involving USB peripherals. See the [upstream instructions](https://github.com/vadimgrn/usbip-win2/tree/v.0.9.8.1#install-usbip). Keep Secure Boot, memory integrity and signature enforcement enabled.

Use the official x64 0.9.8.1 installer, with just main files and the client. Verify its Windows signature and release SHA-256 `38cad6d4432b52d5bb9409d9ad03b72fdffc4ada4cd3a48fbeca1a2752a8518a`. Verify the installed USBip host controller and driver signatures. Complete a restart if Windows requests one. Never install a test certificate or use a driver testing mode. Do not replace an existing USB/IP installation without reviewing its other users.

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
& $python .\pc\test_usb_hardware.py $helper
& .\pc\dist\AirMic.exe --usb-mic
~~~

The hardware test reads only the new AirMic WASAPI input. It checks frequency content, gain, mute, resume, digital silence, disconnect and removal. It attempts two simultaneous recording clients. Check for an explicit second-client skip in the log. No recorded audio is written to disk.

## Results and limitations

On Windows 11 build 28000, both USB/IP driver binaries and catalogs passed Windows signature checks. With Secure Boot and memory integrity still enabled, Windows loaded its USB audio class driver and exposed one 48 kHz mono input and no new playback endpoint. Two independent shared WASAPI clients recorded 1 kHz and 1.5 kHz tones and returned silence on mute and disconnect. Closing the helper removed the endpoint. The packaged app also passed two synthetic speech sessions through its real QR pairing, pinned TLS, default filters and Windows shared capture.

**First phone test.** An Android phone connected to the 1.4-dev receiver over Wi-Fi. Windows initially selected **Line (2- AirMic)** as its default microphone. That input disappeared about ten seconds after the phone connected. A later check showed AirMic sending audio to **Line 1 (Virtual Audio Cable)**. We could not confirm which input carried the voice during the initial check. This check took place before the restart requested by the installer.

**After the restart.** The receiver opened as AirMic.exe and was monitoring the phone on headphones. Selecting **AirMic USB mic** while the phone stayed connected created **Line (2- AirMic)**. Windows selected it as the default microphone for general use, multimedia and communications.

**Live phone check.** A 15-second meter check opened only that mono 48 kHz WASAPI input. Ten of the 15 one-second intervals had a 50 ms RMS level above −50 dBFS. No audio was saved or played back during this check. After the old virtual cable was uninstalled, the phone stayed connected, Windows kept the AirMic input and the speaker defaults were unchanged.

**Still to verify.** Repeat the [live phone check](#verify-the-phone-signal) on the final package with its assigned ID. Check intelligibility in a real call, Wi-Fi latency, long sessions, suspend and resume, and sustained USB capture after a Windows restart. Other Windows builds, recovery from driver failures and simultaneous use with other USB/IP software also need testing. The synthetic speech runs used a local sender and cannot measure phone-to-PC latency.

## Before publishing the USB build

1. Confirm the [registry entry](https://github.com/pidcodes/pidcodes.github.com/tree/master/1209) identifies AirMic and DramaLama25. Check the assigned number against the merged request. A pending pull request or a successful CI check does not allocate an ID.
2. Update the USB descriptor, lab serial, process lock and test-only notices in [the helper](../experiments/usb-mic/src/main.rs). Set the receiver version, update the setup guides and review the [release checklist](../CONTRIBUTING.md#before-a-release).
3. Rebuild the helper and Windows receiver from a clean checkout. Compare the embedded helper and APK with the intended files byte for byte. Verify the APK signing certificate and retain third-party notices. Keep the USB/IP installer separate.
4. Repeat the shared capture test and [live phone check](#verify-the-phone-signal) using the release build. Verify the assigned hardware ID in Device Manager and check the same input after a restart. Test switching back to a cable and confirm the speaker selection.
5. Generate checksums from the final downloads. Review the release notes, assets and source commit before publishing. Never upload the private test executable.

## Rollback

Close the test receiver and check the Windows recording defaults. Select another microphone in your call app. If you have an existing virtual cable, select the playback end in AirMic and the recording end in the call app. OBS and VLC can use the local WAV stream instead. To remove the USB/IP software completely, first ensure no other program relies on it. Use Windows **Settings → Apps → Installed apps → USBip** and the vendor's uninstaller. Allow time for USB devices to reconnect and restart Windows when convenient if requested. Never delete driver files manually.
