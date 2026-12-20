# Following one audio block

1. **Android** — [MicInput](../android/src/MicInput.java) chooses the recorder and route. [MicGain](../android/src/MicGain.java) levels the signal and limits peaks. [StreamService](../android/src/StreamService.java) keeps capture in a foreground service while the screen is locked. The phone meter measures the signal before Windows filters.
2. **Pairing** — [Scanner](../android/src/Scanner.java) decodes camera frames locally. [Pairing](../android/src/Pairing.java) accepts a private IPv4 address, checks the certificate fingerprint and authenticates. [Receiver](../pc/receiver.py) admits one live phone. Switching receiver interfaces or reopening the receiver rotates the pairing material.
3. **Windows filters** — [audio.py](../pc/audio.py) runs optional [echo cancellation](../pc/echo.py) before low cut, RNNoise, gate and gain. This gives the echo canceller a consistent signal. A digital mute resets the denoiser and gate so previous speech cannot bleed into a silent block.
4. **Outputs** — The receiver sends processed blocks to the selected route and any local WAV clients. Cable and monitor routes use PortAudio. The playback buffer drops stale audio when full and emits silence after an underrun while rebuilding a short reserve. The [private USB route](DRIVER.md#what-runs-locally) uses a bounded queue and a pipe to a Rust helper that presents a Windows line input. Check the destination app’s input meter to verify the final connection.

## Interruptions and reconnects

Each local WAV player starts with a three-block reserve. Its queue holds the newest ten blocks and expires audio at 100 ms. After a gap longer than 120 ms, monitor playback discards incomplete audio and resampling state. The meter reading falls to zero and the display fades.

Changing PC mute or disconnecting the phone clears the receiver’s output queues. The receiver tags each incoming block when its first bytes arrive. A mute transition during the remaining read or filtering invalidates that block. The phone thread resets the denoiser, low cut and gate before processing the next block. AirMic cannot recall samples already passed to Windows or a media player.

## On the wire

The pairing QR contains `AirMic1|address|port|fingerprint|token`. The fingerprint is the SHA-256 of the current certificate. The token is 16 random bytes represented as 32 hexadecimal characters. Never put a real code, QR screenshot or access URL into a bug report.

The phone connects over TCP (normally 48765) using TLS 1.2 or newer. After checking the certificate it sends the ASCII token and a newline. A single response byte indicates acceptance (`Y`), a bad token (`N`) or a busy receiver (`B`). The phone then sends consecutive blocks of 480 signed 16-bit little-endian samples. Each block is 960 bytes of 48 kHz mono PCM, or 10 ms. Reads can split blocks. Audio is uncompressed, about 96 kB/s before network overhead. Keep all wire values independent of display language.

## Privacy and trust boundaries

| Activity | Data and lifetime |
| --- | --- |
| Pairing and capture | Camera frames stay on the phone. The PC loads a newly generated TLS identity using a temporary file. The phone streams to the address in the code. No recordings or account are required. Anyone with the current pairing code on the permitted subnet can attempt to use the receiver. |
| Mute and stop | Phone mute sends silence while capture continues. PC mute silences output after audio reaches the PC. [SessionControls](../android/src/SessionControls.java) ties each mute action to a session and a button state. Delayed actions from the previous session are ignored. Stop on Android releases capture. Close the receiver to end the session and invalidate the code. |
| Echo cancellation | While enabled and connected, Windows loopback reads the selected playback mix, potentially including other apps. It uses short in-memory buffers. PC mute pauses processing. Phone mute leaves the playback reference active. |
| Local WAV | Copying the URL starts a loopback-only HTTP service on a random port. Apps on this PC with the URL can listen, including across phone reconnects. Remember that clipboard software can retain URLs. Restart the receiver to invalidate one. |
| APK transfer | The optional temporary HTTP listener on TCP 48766 serves the APK on the selected network. The server checks the five-minute deadline on every new request, even if a dialog delays the countdown. The file transfer is unencrypted and independent of the pinned audio session. Use USB for installation on untrusted networks. |
| Driver setup | Windows 1.4-dev has no driver downloader or installer. The optional USB route uses a separately installed USB/IP client. The sound settings button opens Windows Settings. |
| Private USB route | USB/IP runs on the PC’s loopback interface. Windows apps with microphone access can capture the processed audio. Windows may select this input as its default when it appears. Closing the receiver removes the input and leaves the USB/IP driver installed. |
| Preferences | Android saves mic settings locally, including the selected device name and whether it was shared by multiple devices. Android audio port IDs are kept in memory only. [InputChoice](../android/src/InputChoice.java) refuses ambiguous saved selections. A manual Windows language choice is stored under the current user's local application data. |

Use only a trusted LAN. Allow the receiver on the Windows private firewall profile. Do not expose the listeners through your router. Treat connecting apps and audio drivers as separate software with their own recording and privacy controls.
