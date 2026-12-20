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
        try (Socket socket = new Socket();
             SSLSocket tls = pair.connect(socket, true);
             OpusOutput output = new OpusOutput(pair, tls);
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
                ByteBuffer pcm = ByteBuffer.allocate(3840).order(ByteOrder.LITTLE_ENDIAN);
                if (i < 100 || (i >= 120 && i < 220)) {
                    for (int j = 0; j < 480; j++) {
                        float a = (float)(.25 * Math.sin(2 * Math.PI * 1000 * j / 48000));
                        float b = (float)(.18 * Math.sin(2 * Math.PI * 1500 * j / 48000));
                        pcm.putFloat(i < 100 ? a : b);
                        pcm.putFloat(i < 100 ? b : a);
                    }
                }
                output.write(pcm.array());
                long delay = start + (i + 1) * 10000000L - System.nanoTime();
                if (delay > 0) Thread.sleep(delay / 1000000, (int)(delay % 1000000));
            }
        }
        System.out.println("PASS: synthetic Opus stream finished.");
    }
}
