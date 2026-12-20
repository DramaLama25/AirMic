# Following one Studio audio block

1. **Android** — [MicInput](../android/src/MicInput.java) chooses the recorder and route. [MicGain](../android/src/MicGain.java) levels the signal and limits peaks. [StreamService](../android/src/StreamService.java) keeps capture in a foreground service while the screen is locked. The phone meter measures the signal before Windows filters.
2. **Pairing** — [Scanner](../android/src/Scanner.java) decodes camera frames locally. [Pairing](../android/src/Pairing.java) accepts a private IPv4 address, checks the certificate fingerprint and authenticates. [Receiver](../pc/receiver.py) admits one live phone. Switching receiver interfaces or reopening the receiver rotates the pairing material.
3. **Windows filters** — [audio.py](../pc/audio.py) runs optional [echo cancellation](../pc/echo.py) before low cut, independent DeepFilterNet3 or RNNoise processing on each channel, a linked gate and gain. This gives the echo canceller a consistent signal. A digital mute resets the denoiser and gate so previous speech cannot bleed into a silent block.
4. **Outputs** — The receiver sends processed blocks to the selected route and any local WAV clients. Cable and monitor routes use PortAudio. The playback buffer drops stale audio when full and emits silence after an underrun while rebuilding a short reserve. The [private USB route](DRIVER.md#what-runs-locally) uses a bounded queue and a pipe to a Rust helper that presents a Windows line input. Check the destination app’s input meter to verify the final connection.

## Interruptions and reconnects

Each local WAV player starts with a three-block reserve. Its queue holds the newest ten blocks and expires audio at 100 ms. After a gap longer than 120 ms, monitor playback discards incomplete audio and resampling state. The meter reading falls to zero and the display fades.

Changing PC mute or disconnecting the phone clears the receiver’s output queues. The receiver tags each incoming block when its first bytes arrive. A mute transition during the remaining read or filtering invalidates that block. The receiver resets echo, the denoiser, low cut and gate before processing the next block. Android binds a recorder to the mute revision it opened under. Unmute starts a fresh recorder, including when both taps happened while a network write was blocked. A reset on the existing connection clears audio history on resume and route changes. Android discards the block at a change of input ID. Even a complete read may have finished on the old route before the system reported the new ID. AirMic cannot recall samples already passed to Windows or a media player.

## On the wire

The pairing QR contains `AirMic2|address|port|fingerprint|token`. The fingerprint is the SHA-256 of the current certificate. The token is 16 random bytes represented as 32 hexadecimal characters. Never put a real code, QR screenshot or access URL into a bug report.

The phone pins the exact certificate before sending a request over TLS on TCP 48765. A single receiver can accept one live stream. The receiver reads 33 bytes first. All command characters use ASCII.

| Request | Reply |
| --- | --- |
| 32-character token followed by `U` | Opus mode. The reply contains `U`, 16 random control bytes, a fresh 32-byte audio key and a two-byte UDP port in network order. |
| Token, then ASCII X and a 16-byte marker consisting of `AirMic PCM v2` padded on the right with three spaces | Framed PCM. The receiver replies with X and 16 session control bytes. An old Studio receiver can reject the complete 49-byte message without reading audio. |
| Token, then L and the 16-byte connection key | Optional link monitor. Only the current audio peer can open one. B means the previous monitor is closing and N means denied. |
| 32-character token followed by LF | For earlier Studio clients using fixed stereo Float32, `F` and 16 random binary bytes scoped to this audio connection. `B` means busy and `N` means denied. Legacy clients expect a different acknowledgment. |
| Token followed by `?`, `1` or `0` and the 16-byte connection key | Query, enable or disable PC noise reduction in a separate TLS session. Returns `1`, `0` or `N`. The key expires with the stream. |
| `J` followed by 32 ASCII spaces | Nearby request. The PC returns `V` and six ASCII digits. Android sends `Y` on explicit confirmation. Windows can then approve and send `P` plus the 32-character token over this TLS connection. Rejection returns `N` or closes the connection. |
| `P` followed by eight PIN digits padded on the right with 24 ASCII spaces | `P` and the ASCII token on success, otherwise `N`. A used PIN cannot be recovered by cancelling after submission. |

**Nearby PCs.** While unpaired, Android sends the eight-byte `AirMic2?` local broadcast to UDP 48767 roughly once a second for up to 20 seconds on the foreground home screen. Windows listens for broadcasts on a wildcard IPv4 socket and only replies to addresses in the selected subnet, using the selected local address. Replies contain the first four QR fields. The listener limits responses to one per source in 900 ms and eight sources per interval. It pauses replies during a call, PIN display, APK sharing or a pending comparison. To disable nearby requests on Windows, launch with `--no-nearby`.

A nearby listing alone is untrusted. Tap it on the phone and verify **both** the last 12 uppercase fingerprint digits and the random six-digit request code on both screens. The first value identifies the PC certificate pinned by the phone. The second distinguishes individual requests. Android confirmation precedes Windows approval. Only one request can wait for approval and it expires after 30 seconds. Pairing never starts capture. Anyone who receives the token can reuse it while this PC session lasts. Reopen Studio to invalidate all pairings.

**Find PC** broadcasts the first four QR fields on the selected subnet to UDP 48767 for at most 90 seconds. No token, PIN or audio is broadcast. Android listens for 12 seconds, checks the source address and shows the last 12 fingerprint digits in uppercase. Compare them on both screens before entering the PIN. A hostile network can send fake announcements. Five PIN attempts, expiration, cancellation, successful redemption or a new connection close the invitation.

### Studio 0.4.1 uncompressed streaming

[StudioPcm](../android/src/StudioPcm.java) assembles partial reads and compares the two input channels before gain. A valid block needs at least one channel at or above 0.0005 RMS (about −66 dBFS) to count. Twenty consecutive active blocks with identical samples confirm mono. One active block with differing samples confirms stereo. Quiet blocks keep the previous status and interrupt the run of matching blocks. Status resets when the recorder or actual input changes. A one-channel recorder is mono from the start. The Android format cannot establish the physical converter’s precision.

[PcmOutput](../android/src/PcmOutput.java) packs a one-byte header and 480 frames of little-endian audio every 10 ms. The high nibble gives the sample width in bytes, 2 for signed PCM16, 3 for packed signed PCM24 or 4 for Float32. Integer encoding rounds and clips normalized samples. The low nibble selects the payload.

| Low nibble | Input status | Payload |
| --- | --- | --- |
| 0 | Checking | Two interleaved channels, left first |
| 1 | Mono | One channel, duplicated on Windows |
| 2 | Stereo | Two interleaved channels, left first |
| 5 | Previously confirmed mono, but quiet samples differ | Both channels preserved |

Bit 7 marks a reset. Clear it before decoding the width. This single-byte message has no payload and only accepts statuses 0 through 2. Mute and route changes send resets. Ordinary samples rounded to zero stay in the stream without flushing queued speech. The final revision check happens after packing and before the socket write. Windows [validates the header](../pc/pcm_stream.py) before reading a bounded payload. Width and layout can change at every frame boundary. The receiver also accepts older Studio Float32 blocks of 3,840 bytes with the original login.

### Resuming after PC mute

Studio 0.4.1 uses framed PCM v2. After PC unmute the Windows reader sends ASCII R and the four-byte big-endian mute revision over the audio TLS connection. It ignores queued audio until the same marker appears in the return stream. A dedicated Android reader signals the recording loop. The recording thread releases the previous recorder and returns that marker before opening another. This keeps old samples and pending TLS writes on the discarded side of the marker. Replies from earlier mute cycles cannot release the current hold.

Windows also accepts the 0.4 v1 login and the earlier fixed-width Float32 login. For those clients, Windows drops reads spanning a mute boundary and drains complete frames currently waiting in TLS or the socket. It cannot identify muted samples still in transit or buffered on the old phone. Update both apps to 0.4.1 for coordinated resume.

### Link measurements

The Android monitor connects over separate pinned TLS after the first live input. [LinkStats](../pc/link_stats.py) measures a round trip on the PC’s monotonic clock roughly once a second. Each request is ASCII Q and four random bytes. The phone echoes ASCII L, the same four bytes and one binary channel status (0, 1 or 2). The response deadline is 1.5 s. Current framed PCM status takes precedence over that hint. Hints expire after three seconds. Losing the monitor leaves audio running. The result includes control transport and phone scheduling time and excludes audio buffers, processing and output.

For Opus, count missing authenticated sequence positions over five seconds before redundant frame recovery. For a gap straddling the start of the window, estimate missing packet times evenly between the adjacent arrivals. A late datagram cannot undo a gap after a newer one was accepted. Initial setup silence and gaps due to a PC unmute key change are excluded. Suppress stale loss after 500 ms without usable packets. The uncompressed TCP transport exposes no equivalent figure.

### Windows output

The PC reassembles split reads. With all filters disabled and 0 dB gain, valid normalized samples pass unchanged to the local IEEE Float WAV. The virtual USB input converts once to signed integer PCM32. AEC uses 16-bit samples internally. Noise suppression and limiting change the signal. See [USB framing](DRIVER.md#what-runs-locally) and the [DeepFilterNet worker](../experiments/denoise/README.md).

## Optional Opus transport

[OpusOutput](../android/src/OpusOutput.java) uses [libopus](../android/opus/encoder.c) through JNI. [The receiver](../pc/wireless.py) starts its UDP socket only after TLS login, on the selected interface. It prefers UDP 48765, sharing the TLS port number. If another program or Windows reserves that UDP port, Windows selects an available port and the receiver returns it over pinned TLS. Discovery remains separate. Bad tags, stale sequence numbers and other source addresses are ignored.

A packet begins with a big-endian unsigned 64-bit sequence number followed by AES-256-GCM ciphertext and a 16-byte tag. The nonce combines ASCII AMU1 and the sequence number. Each call uses a new random key. The cleartext inside the encryption contains one mode byte and zero, one or two constant-size 160-byte Opus frames at 128 kbit/s. Mode 0 marks setup, mute or a reset. Ordinary unmuted zeroes go through the encoder so pending speech can finish. Mode 1 starts a fresh encoder, mode 2 is the second block, and mode 3 continues. Modes 2 and 3 carry the current frame followed by a recovery copy of the previous one. The receiver reconstructs a missing frame before decoding the current one. After two or more losses it clears the queue and restarts without predicting earlier speech.

The phone sends encrypted silence probes every 250 ms until the receiver replies with ASCII A over TLS. Only then can capture begin. During streaming the PC sends a K heartbeat on TLS about once a second. A four-second UDP interruption ends the call. On PC unmute, R followed by 16 fresh bytes over TLS sets new GCM associated data for all subsequent packets. The 0.4.1 sender discards the old recorder and resets Opus before sending live audio under that binding. On Android mute it checks the capture revision after encoding and again before sending. If mute arrived after encryption, the sender skips that packet number and uses a fresh one for silence. That intentional gap may appear in the loss meter. A packet from before the mute cannot authenticate with the new binding. No extra TLS settings, certificates or long-lived keys are installed.

## Privacy and trust boundaries

| Activity | Data and lifetime |
| --- | --- |
| Pairing and capture | Camera frames stay on the phone. The PC loads a newly generated TLS identity using a temporary file. The phone streams to the address in the code. No recordings or account are required. Anyone with the current pairing code on the permitted subnet can attempt to use the receiver. |
| Mute and stop | Phone mute sends silence while capture continues. PC mute silences output after audio reaches the PC. [SessionControls](../android/src/SessionControls.java) ties each mute action to a session and a button state. Delayed actions from the previous session are ignored. Stop on Android releases capture. Close the receiver to end the session and invalidate the code. |
| Echo cancellation | While enabled and connected, Windows loopback reads the selected playback mix, potentially including other apps. It uses short in-memory buffers. PC mute pauses processing. Phone mute leaves the playback reference active. |
| Local WAV | Copying the URL starts a loopback-only HTTP service on a random port. Apps on this PC with the URL can listen, including across phone reconnects. Remember that clipboard software can retain URLs. Restart the receiver to invalidate one. |
| APK transfer | The optional temporary HTTP listener on TCP 48766 serves the APK on the selected network. The server checks the five-minute deadline on every new request, even if a dialog delays the countdown. The file transfer is unencrypted and independent of the pinned audio session. Use USB for installation on untrusted networks. |
| Driver setup | Only the explicit setup option downloads the pinned x64 USBip installer from GitHub. Admin approval opens the vendor wizard. Windows may contact certificate services to verify its signature. The download stays in temporary storage during setup. See [USB setup](DRIVER.md#reproduce-the-private-test). Audio stays on the local network. |
| Private USB route | USB/IP runs on the PC’s loopback interface. Windows apps with microphone access can capture the processed audio. Windows may select this input as its default when it appears. Closing the receiver removes the input and leaves the USB/IP driver installed. |
| Preferences | Android saves mic settings locally, including the selected device name and whether it was shared by multiple devices. Android audio port IDs are kept in memory only. [InputChoice](../android/src/InputChoice.java) refuses ambiguous saved selections. A manual Windows language choice is stored under the current user's local application data. |

Use only a trusted LAN. Allow the receiver on the Windows private firewall profile. Do not expose the listeners through your router. Treat connecting apps and audio drivers as separate software with their own recording and privacy controls.
