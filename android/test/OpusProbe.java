package local.airmic.phone;

import java.io.*;
import java.net.Socket;
import java.nio.*;
import javax.net.ssl.SSLSocket;

/** Emulator only. Exercise the exact APK classes and JNI library with
 * synthetic tones. No Activity, microphone permission or audio hardware. */
public final class OpusProbe {
    public static void main(String[] args) throws Exception {
        String qr = new BufferedReader(new InputStreamReader(System.in, "US-ASCII")).readLine();
        Pairing pair = new Pairing(qr);
        SessionControls controls = new SessionControls();
        int[] checksUntilMute = {0};
        try (Socket socket = new Socket();
             SSLSocket tls = pair.connect(socket, true);
             OpusOutput output = new OpusOutput(pair, tls, revision -> {
                 if (revision >= 0 && checksUntilMute[0] > 0 && --checksUntilMute[0] == 0)
                     controls.applyMute(controls.muteAction());
                 return controls.canSend(revision);
             });
             Socket link = new Socket()) {
            Thread monitor = new Thread(() -> {
                try {
                    pair.reportLink(link, () -> 2);
                } catch (Exception e) {
                    if (!link.isClosed()) throw new AssertionError(e);
                }
            });
            monitor.setDaemon(true);
            monitor.start();
            long start = System.nanoTime();
            for (int i = 0; i < 245; i++) {
                // Force the transition after encoding, then on a later
                // block after sealing. Feed nonzero audio even while muted.
                if (i == 100) checksUntilMute[0] = 2;
                if (i == 120) controls.applyMute(controls.muteAction());
                if (i == 220) checksUntilMute[0] = 3;
                ByteBuffer pcm = ByteBuffer.allocate(3840).order(ByteOrder.LITTLE_ENDIAN);
                for (int j = 0; j < 480; j++) {
                    float a = (float)(.25 * Math.sin(2 * Math.PI * 1000 * j / 48000));
                    float b = (float)(.18 * Math.sin(2 * Math.PI * 1500 * j / 48000));
                    pcm.putFloat(i < 120 ? a : b);
                    pcm.putFloat(i < 120 ? b : a);
                }
                // Genuine digital silence before the first mute must not
                // discard the preceding speech or reset the encoder.
                if (i == 98) java.util.Arrays.fill(pcm.array(), (byte)0);
                boolean sent = output.writeCaptured(pcm.array(), controls.revision());
                if (output.needsFreshRecorder()) {
                    // Simulate the old recorder being released. Even a second
                    // queued block must stay silent until the new one opens.
                    if (output.writeCaptured(pcm.array(), controls.revision()))
                        throw new AssertionError("Buffered audio survived PC unmute");
                    output.beforeOpen();
                }
                boolean muted = (i >= 100 && i < 120) || i >= 220;
                if (controls.muted() != muted || (muted && sent))
                    throw new AssertionError("Unexpected Opus mute state at block " + i);
                long delay = start + (i + 1) * 10000000L - System.nanoTime();
                if (delay > 0) Thread.sleep(delay / 1000000, (int)(delay % 1000000));
            }
        }
        System.out.println("PASS: synthetic Opus stream finished.");
    }
}
