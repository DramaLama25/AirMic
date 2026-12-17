# Can we replace the virtual audio cable?

**The current release still uses a cable for the Windows microphone picker.** If the receiving app accepts a live WAV URL, try the [local stream](USER-GUIDE.md#open-source-setup-for-obs-vlc-or-ffmpeg) first. Do not install experimental drivers to run AirMic.

## Why a working meter can still mean silence

The receiver has audio as soon as its meter moves. Discord and most games ask Windows for a recording device. Sending PCM to a normal playback device only plays it out loud. A virtual cable gives us a playback end to write to and a recording end the call app can read. A cable also creates another possible system playback destination. If Windows or an installer selects it, desktop sounds can enter your calls.

The optional [VAC Lite](https://vac.muzychenko.net/en/download.htm) installer is proprietary and limited to private home use unrelated to income. That makes it unsuitable as the only option for an open-source project. It stays outside our distribution.

## A recording-only route worth testing

1. Feed the receiver's **processed and muted** PCM to a local helper through a bounded queue. During a stall, emit silence and discard stale audio on reconnect. Keep the current cable and WAV paths available.
2. Present one USB Audio Class 2 capture interface and zero playback interfaces with [usbip-audio](https://github.com/network-audio/usbip-audio/tree/58032ab0664ffec1d0c178f40a3a69359c21f597). Keep USB/IP strictly on loopback. The phone still uses AirMic's encrypted protocol.
3. Attach only this device through [usbip-win2](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1). Windows supplies its [USB Audio 2.0 class driver](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/usb-2-0-audio-drivers). The aim is one recording endpoint called AirMic and no new speaker endpoint.

This route needs a third-party USB/IP driver and administrator approval for installation. It avoids maintaining our own kernel driver and its [signing process](https://learn.microsoft.com/en-us/windows-hardware/drivers/dashboard/driver-signing-offerings). A signed installer and a Windows-trusted driver catalog are separate checks. Keep Secure Boot, memory integrity and driver signature enforcement enabled.

## What we have verified

- The pinned upstream library passed 16 unit and 5 protocol tests locally. Those tests exercise software, without a Windows device attached.
- [Our experiment](../experiments/usb-mic/tests/capture.rs) creates a mono, 48 kHz, capture-only device **in memory**. Two 5 ms requests return 80 USB microframes. All 480 signed 16-bit samples, including both extremes and silence, survived alignment into 32-bit slots. No driver, server, network connection or microphone is used by the test itself.
- The x64 installer from the linked usbip-win2 release matched SHA-256 `38cad6d4432b52d5bb9409d9ad03b72fdffc4ada4cd3a48fbeca1a2752a8518a` and passed Windows Authenticode verification. We did not run it or verify installation of the kernel components.

To repeat the format test, install Rust 1.88+ with Cargo and a working linker. From the project root run the following command. Cargo fetches the pinned dependency on the first run. This optional experiment is excluded from both applications.

~~~powershell
cargo test --locked --manifest-path experiments/usb-mic/Cargo.toml
~~~

## Before offering this to users

- On a disposable Windows 11 system, verify the package, catalog, device identity and license terms. Use appropriate USB identifiers. Test installation, reboot, upgrade, removal and coexistence with other USB/IP clients. Never take over another application's device.
- Check privacy and local access. Loopback alone does not authenticate another process on a shared PC. Restrict access to the intended client, and ensure recording stops promptly on disconnect, mute, crash and sign-out.
- Confirm Windows opens mono capture in shared mode. Test the microphone picker, recordings, simultaneous clients and an actual call. Compare latency, clock drift, underruns, echo and reconnects against the cable.
- Confirm the original default playback and recording devices remain unchanged. Test a physical PC with security features enabled before making a compatibility claim.

The in-memory result answers the format question. Reliable Windows enumeration and day-to-day call quality remain open.
