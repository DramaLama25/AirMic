package local.airmic.phone;

import java.io.*;
import java.net.*;
import java.nio.ByteBuffer;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import java.util.function.IntPredicate;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import javax.net.ssl.SSLSocket;

/** Optional Wi-Fi transport. TLS authenticates the receiver and supplies
 * fresh keys for this call. No audio leaves before the UDP route is tested. */
final class OpusOutput extends OutputStream {
    private static final byte[] SILENCE = new byte[3840];
    private final OpusEncoder encoder;
    private final IntPredicate canSend;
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
    private volatile boolean restartRequired;
    private volatile boolean closed;

    OpusOutput(Pairing target, SSLSocket tls) throws IOException, GeneralSecurityException {
        this(target, tls, revision -> true);
    }

    OpusOutput(Pairing target, SSLSocket tls, IntPredicate canSend)
            throws IOException, GeneralSecurityException {
        this.canSend = canSend;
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
                            restartRequired = true;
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

    // After PC unmute, no audio from the old recorder may use the new
    // binding. Keep sending reset markers until a fresh recorder is opened.
    boolean needsFreshRecorder() { return restartRequired; }

    synchronized void beforeOpen() { restartRequired = false; }

    synchronized void resetHistory() { body[0] = 0; }

    @Override public void write(int value) throws IOException {
        throw new IOException("A complete stereo block is required");
    }

    @Override public void write(byte[] pcm) throws IOException {
        // Setup probes and route resets have no live capture revision.
        sendBlock(pcm, -1, Arrays.equals(pcm, SILENCE));
    }

    boolean writeCaptured(byte[] pcm, int revision) throws IOException {
        // Even digital zeroes from an unmuted recorder belong to the stream.
        // Encoding them keeps pending speech and decoder history intact.
        return sendBlock(pcm, revision, false);
    }

    private synchronized boolean sendBlock(byte[] pcm, int revision, boolean reset) throws IOException {
        if (closed || pcm.length != SILENCE.length)
            throw new IOException("Opus session closed or invalid frame");
        boolean allowed = !reset && !restartRequired && canSend.test(revision);
        int length = 1;
        if (allowed) {
            encoder.encode(pcm, encoded, body[0] == 0);
            if (body[0] < 3) body[0]++;
            if (body[0] > 1) {
                System.arraycopy(body, 1, body, 161, 160);
                length += 160;
            }
            System.arraycopy(encoded, 0, body, 1, 160);
            length += 160;
            // Mute may have changed during encoding. Replace this frame
            // before sealing to avoid a needless gap in the sequence.
            allowed = canSend.test(revision);
            if (!allowed) length = 1;
        }
        // A silent packet carries no previous speech. The next live frame
        // starts with an empty libopus lookahead and no recovery copy.
        if (length == 1) resetHistory();
        seal(length);
        if (allowed && !canSend.test(revision)) {
            allowed = false;
            if (length > 1) {
                // The old packet is already sealed. Burn its sequence even
                // though we never sent it, then seal a fresh silence marker.
                resetHistory();
                seal(1);
            }
        }
        udp.send(packet);
        return allowed;
    }

    private void seal(int length) throws IOException {
        // Never reuse a nonce, including failed sends and preset changes.
        if (sequence == Long.MAX_VALUE) throw new IOException("Opus session exhausted");
        ByteBuffer.wrap(nonce).putLong(4, sequence++);
        System.arraycopy(nonce, 4, wire, 0, 8);
        try {
            cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(128, nonce));
            if (binding != null) cipher.updateAAD(binding);
            int size = cipher.doFinal(body, 0, length, wire, 8);
            packet.setLength(size + 8);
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
