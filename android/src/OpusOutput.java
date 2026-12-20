package local.airmic.phone;

import java.io.*;
import java.net.*;
import java.nio.ByteBuffer;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import javax.net.ssl.SSLSocket;

/** Optional Wi-Fi transport. TLS authenticates the receiver and supplies
 * fresh keys for this call. No audio leaves before the UDP route is tested. */
final class OpusOutput extends OutputStream {
    private static final byte[] SILENCE = new byte[3840];
    private final OpusEncoder encoder;
    private final DatagramSocket udp;
    private final DatagramPacket packet;
    private final Cipher cipher;
    private final SecretKeySpec key;
    private final byte[] encoded = new byte[160];
    // 0 silent, 1 first active block, 2 second, 3 steady state.
    private final byte[] body = new byte[321];
    private final byte[] nonce = {'A', 'M', 'U', '1', 0, 0, 0, 0, 0, 0, 0, 0};
    private final byte[] wire = new byte[8 + 321 + 16];
    private long sequence;
    private byte[] binding;
    private boolean discard;
    private volatile boolean closed;

    OpusOutput(Pairing target, SSLSocket tls) throws IOException, GeneralSecurityException {
        byte[] raw = new byte[32];
        DataInputStream input = new DataInputStream(tls.getInputStream());
        input.readFully(raw);
        int port = input.readUnsignedShort();
        if (port < 1024) throw new IOException("Invalid Opus port");
        key = new SecretKeySpec(raw, "AES");
        Arrays.fill(raw, (byte)0);
        cipher = Cipher.getInstance("AES/GCM/NoPadding");
        packet = new DatagramPacket(wire, wire.length, target.host, port);
        encoder = new OpusEncoder();
        try {
            udp = new DatagramSocket();
        } catch (IOException | RuntimeException e) {
            encoder.close();
            throw e;
        }
        try {
            udp.connect(target.host, port);
            // A lost initial datagram must not prevent startup. The
            // receiver acknowledges the first authenticated probe over TLS.
            tls.setSoTimeout(4500);
            probe(input);
            Thread monitor = new Thread(() -> {
                try {
                    while (!closed) {
                        int command = input.read();
                        if (command == 'K') continue;
                        if (command != 'R') break;
                        byte[] next = new byte[16];
                        input.readFully(next);
                        synchronized (this) {
                            binding = next;
                            discard = true;
                            resetHistory();
                        }
                    }
                } catch (IOException disconnected) {
                    // A PC exit, missing heartbeat or local Stop ends the feed.
                } finally {
                    close();
                }
            }, "AirMic UDP session");
            monitor.setDaemon(true);
            monitor.start();
        } catch (IOException | RuntimeException e) {
            close();
            throw e;
        }
    }

    private boolean probing = true;

    private void probe(DataInputStream input) throws IOException {
        java.util.Timer retries = new java.util.Timer("AirMic UDP setup", true);
        try {
            retries.schedule(new java.util.TimerTask() {
                @Override public void run() {
                    synchronized (OpusOutput.this) {
                        if (!probing || closed) return;
                        try {
                            write(SILENCE);
                        } catch (IOException e) {
                            try { input.close(); } catch (IOException ignored) { }
                        }
                    }
                }
            }, 0, 250);
            if (input.read() != 'A') throw new IOException("No UDP receiver");
            synchronized (this) { probing = false; }
        } finally {
            retries.cancel();
        }
    }

    synchronized void resetHistory() { body[0] = 0; }

    @Override public void write(int value) throws IOException {
        throw new IOException("A complete stereo block is required");
    }

    @Override public synchronized void write(byte[] pcm) throws IOException {
        if (closed || pcm.length != SILENCE.length || sequence == Long.MAX_VALUE)
            throw new IOException("Opus session closed or invalid frame");
        int length = 1;
        if (discard || Arrays.equals(pcm, SILENCE)) {
            // Discard the in-flight block on PC unmute. Reset libopus before
            // accepting further audio so its lookahead cannot leak old sound.
            discard = false;
            // Mute must never carry a redundant copy of the preceding speech.
            body[0] = 0;
        } else {
            encoder.encode(pcm, encoded, body[0] == 0);
            if (body[0] < 3) body[0]++;
            if (body[0] > 1) {
                System.arraycopy(body, 1, body, 161, 160);
                length += 160;
            }
            System.arraycopy(encoded, 0, body, 1, 160);
            length += 160;
        }
        // Never reuse a nonce, including failed sends and preset changes.
        ByteBuffer.wrap(nonce).putLong(4, sequence++);
        System.arraycopy(nonce, 4, wire, 0, 8);
        try {
            cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(128, nonce));
            if (binding != null) cipher.updateAAD(binding);
            int size = cipher.doFinal(body, 0, length, wire, 8);
            packet.setLength(size + 8);
            udp.send(packet);
        } catch (GeneralSecurityException e) {
            throw new IOException("Opus encryption unavailable", e);
        }
    }

    @Override public void close() {
        // Interrupt an in-flight send before waiting for the encoder lock.
        closed = true;
        udp.close();
        synchronized (this) { encoder.close(); }
    }
}
