package local.airmic.phone;

import java.io.DataInputStream;
import java.io.IOException;
import javax.net.ssl.SSLSocket;
import java.io.OutputStream;
import java.util.function.IntSupplier;
import java.util.function.IntPredicate;

/** Pack one 10 ms Float32 capture block into a self-describing TLS frame. */
final class PcmOutput extends OutputStream {
    // A quiet, unequal block can follow sustained dual mono. Preserve
    // both channels without changing the last confirmed input label.
    static final int MONO_FULL = 5;
    private final OutputStream sink;
    private final IntSupplier status, bitDepth;
    private final IntPredicate canSend;
    private volatile byte[] requested;
    private byte[] acknowledged;
    private final byte[] frame = new byte[1 + StudioPcm.PACKET_BYTES];

    PcmOutput(OutputStream sink, IntSupplier status, IntSupplier bitDepth) {
        this(sink, status, bitDepth, revision -> true);
    }

    PcmOutput(OutputStream sink, IntSupplier status, IntSupplier bitDepth, IntPredicate canSend) {
        this.canSend = canSend;
        this.sink = sink;
        this.status = status;
        this.bitDepth = bitDepth;
    }

    // TCP can buffer audio sent during PC mute. A resume marker must come
    // from the capture thread AFTER the old recorder has been released, so
    // no old samples (even inside Android's recorder) can follow that marker.
    void watchResume(SSLSocket tls) throws IOException {
        tls.setSoTimeout(0);
        DataInputStream input = new DataInputStream(tls.getInputStream());
        Thread reader = new Thread(() -> {
            try {
                while (input.read() == 'R') {
                    byte[] marker = new byte[5];
                    marker[0] = 'R';
                    input.readFully(marker, 1, 4);
                    requested = marker;
                }
            } catch (IOException disconnected) {
                // A failed control read means the audio connection is gone.
            } finally {
                try { tls.close(); } catch (IOException ignored) { }
            }
        }, "AirMic PCM resume");
        reader.setDaemon(true);
        reader.start();
    }

    boolean needsFreshRecorder() { return requested != acknowledged; }

    synchronized void beforeOpen() throws IOException {
        byte[] marker = requested;
        if (marker != acknowledged) {
            sink.write(marker);
            acknowledged = marker;
        }
    }

    @Override public void write(int value) throws IOException {
        throw new IOException("A complete capture block is required");
    }

    @Override public void write(byte[] packet, int offset, int length) throws IOException {
        // StartupSilence has no valid capture revision. A live session can
        // only send microphone data through writeCaptured.
        pack(packet, offset, length, -1, status.getAsInt());
    }

    boolean writeCaptured(byte[] packet, int revision, int proposed) throws IOException {
        return pack(packet, 0, packet.length, revision, proposed);
    }

    private synchronized boolean pack(byte[] packet, int offset, int length, int revision, int mode)
            throws IOException {
        if (length != StudioPcm.PACKET_BYTES || offset < 0 || offset > packet.length - length)
            throw new IOException("Invalid PCM block");
        // Snapshot both controls once. A live settings change takes effect at
        // a packet boundary, never partway through a new sample or header.
        int bits = bitDepth.getAsInt();
        if (mode < StudioPcm.CHECKING || mode > StudioPcm.STEREO ||
                (bits != 16 && bits != 24 && bits != 32))
            throw new IOException("Invalid PCM format");
        int end = offset + length;
        if (mode == StudioPcm.MONO) {
            // A quiet block can differ even when the last active signal was
            // mono. Compare raw bits before quantizing so no detail is lost.
            for (int i = offset; i < end; i += 8) {
                if (readBits(packet, i) != readBits(packet, i + 4)) {
                    mode = MONO_FULL;
                    break;
                }
            }
        }
        frame[0] = (byte)(((bits / 8) << 4) | mode);
        int used = 1;
        int stride = mode == StudioPcm.MONO ? 8 : 4;
        if (bits == 32 && stride == 4) {
            System.arraycopy(packet, offset, frame, used, length);
            used += length;
        } else if (bits == 32) {
            for (int i = offset; i < end; i += stride) {
                System.arraycopy(packet, i, frame, used, 4);
                used += 4;
            }
        } else {
            int scale = 1 << (bits - 1);
            for (int i = offset; i < end; i += stride) {
                float sample = Float.intBitsToFloat(readBits(packet, i));
                int value = Float.isFinite(sample) ? Math.round(sample * scale) : 0;
                value = Math.max(-scale, Math.min(scale - 1, value));
                frame[used++] = (byte)value;
                frame[used++] = (byte)(value >> 8);
                if (bits == 24) frame[used++] = (byte)(value >> 16);
            }
        }
        // Mute can change during conversion, even twice in a single block.
        // Bit 7 means reset/mute, with no sample payload. Ordinary zeroes
        // caused by quantization must never discard queued speech.
        if (!canSend.test(revision)) {
            frame[0] = (byte)(0x80 | ((bits / 8) << 4) | status.getAsInt());
            sink.write(frame, 0, 1);
            return false;
        }
        sink.write(frame, 0, used);
        return true;
    }

    private static int readBits(byte[] block, int i) {
        return (block[i] & 255) | ((block[i + 1] & 255) << 8) |
                ((block[i + 2] & 255) << 16) | (block[i + 3] << 24);
    }

    @Override public void flush() throws IOException { sink.flush(); }
    @Override public void close() throws IOException { sink.close(); }
}
