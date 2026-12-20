package local.airmic.phone;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.util.Arrays;
import java.util.Timer;
import java.util.TimerTask;

/** Assemble complete capture blocks and encode the Studio wire format. */
final class StudioPcm {
    static final int FRAMES = 480;  // 10 ms at 48 kHz, each frame is L then R.
    static final int PACKET_BYTES = FRAMES * 2 * Float.BYTES;
    static final int CHECKING = 0, MONO = 1, STEREO = 2;
    private static final int DUPLICATE_BLOCKS = 20;  // 200 ms of active audio.
    private static final double ACTIVE_ENERGY = FRAMES * .0005 * .0005;  // -66 dBFS RMS.
    enum Format {
        STEREO_FLOAT(48000, 2, true), STEREO_16(48000, 2, false),
        MONO_FLOAT(48000, 1, true), MONO_16(48000, 1, false),
        SCO_16(8000, 1, false);

        final int rate, channels, samples;
        final boolean floating;

        Format(int rate, int channels, boolean floating) {
            this.rate = rate;
            this.channels = channels;
            this.floating = floating;
            samples = rate / 100 * channels;
        }

        static Format[] candidates(boolean bluetooth, int rate, boolean mono) {
            if (bluetooth && rate == 8000) return new Format[]{SCO_16};
            // Explicit mono requests a one-channel AudioRecord. Never open
            // stereo and silently pick one side or mix it down in software.
            if (bluetooth || mono) return new Format[]{MONO_FLOAT, MONO_16};
            return new Format[]{STEREO_FLOAT, STEREO_16, MONO_FLOAT, MONO_16};
        }
    }

    /** A single time budget for all formats on one selected input. A working
     * recorder must never fall back to another format after losing its route. */
    static final class Probe {
        enum Result { WAIT, ACCEPT, RETRY, STOP }
        final long deadline;
        private final Format[] formats;
        private int index;
        private long trialDeadline;
        private boolean confirmed;

        Probe(boolean bluetooth, int rate, boolean mono, long now) {
            formats = Format.candidates(bluetooth, rate, mono);
            deadline = now + (bluetooth ? 15000 : 3000);
        }

        Format next(long now) {
            if (confirmed || now >= deadline || index >= formats.length) return null;
            // Share the remaining grace period among the remaining formats.
            trialDeadline = now + (deadline - now) / (formats.length - index);
            return formats[index++];
        }

        boolean confirmed() {
            return confirmed;
        }

        Result observe(long now, int count, boolean matches) {
            if (confirmed) return count > 0 && matches ? Result.ACCEPT : Result.STOP;
            if (now >= deadline) return Result.STOP;
            if (count > 0 && matches) {
                confirmed = true;
                return Result.ACCEPT;
            }
            if (count < 0 || now >= trialDeadline) return Result.RETRY;
            return Result.WAIT;
        }
    }

    // Bluetooth setup can outlast the PC's five-second read timeout. Send
    // only zeros while the audio thread opens devices and checks the route.
    // close() and writes share a lock so the first live packet cannot overlap
    // a final silence packet. The timer exits as soon as capture starts.
    static final class StartupSilence implements AutoCloseable {
        private final Timer timer = new Timer("AirMic Studio setup", true);
        private final byte[] zeros = new byte[PACKET_BYTES];
        private boolean stopped;

        StartupSilence(OutputStream output, Runnable failed) {
            timer.schedule(new TimerTask() {
                @Override public void run() {
                    synchronized (StartupSilence.this) {
                        if (stopped) return;
                        try {
                            output.write(zeros);
                        } catch (IOException e) {
                            close();
                            failed.run();
                        }
                    }
                }
            }, 0, 10);
        }

        @Override public synchronized void close() {
            stopped = true;
            timer.cancel();
        }
    }

    final Format format;
    final MicGain gain = new MicGain();
    final float[] samples = new float[FRAMES * 2];
    final short[] pcm16;
    final byte[] packet = new byte[PACKET_BYTES];
    private final FloatBuffer wire = ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();
    private int filled;
    private boolean routeReady = true;
    private float lastSco;
    private boolean haveSco;
    // -1 is an observed but unidentified Android default device.
    private static final int UNSEEN = Integer.MIN_VALUE;
    private int routeId = UNSEEN, channels, evidence, duplicateBlocks;
    private boolean mixedRoute;

    StudioPcm(Format format) {
        this.format = format;
        pcm16 = format.floating ? null : new short[format.samples];
        channels = format.channels == 1 ? MONO : CHECKING;
    }

    // The Android default route can change while the AudioRecord stays open.
    // A block straddling two inputs cannot describe either one reliably.
    boolean setRoute(int id) {
        if (routeId == id) return false;
        // The route query happens AFTER the blocking read. Even a full
        // block might belong to the previous input when its ID changes.
        mixedRoute = routeId != UNSEEN || filled != 0;
        routeId = id;
        channels = format.channels == 1 ? MONO : CHECKING;
        duplicateBlocks = 0;
        evidence = CHECKING;
        gain.reset();
        haveSco = false;
        return true;
    }

    int channelStatus() {
        return channels;
    }

    // Inspect the entire normalized block before gain or sanitization. Even
    // one real difference matters. Correlation is not evidence of duplication.
    private int compareChannels() {
        double left = 0, right = 0;
        boolean equal = true;
        for (int i = 0; i < samples.length; i += 2) {
            float l = samples[i], r = samples[i + 1];
            if (!Float.isFinite(l) || !Float.isFinite(r) || Math.abs(l) > 1 || Math.abs(r) > 1)
                return CHECKING;
            left += l * l;
            right += r * r;
            if (l != r) equal = false;
        }
        if (Math.max(left, right) < ACTIVE_ENERGY) return CHECKING;
        return equal ? MONO : STEREO;
    }

    // Commit only after the final mute check. Keep the last confirmed mode
    // through quiet pauses, but never combine separate bursts to infer mono.
    // No downmix is needed: auto-mono already has identical L and R, and the
    // first different frame must reach the PC with both channels intact.
    int proposedStatus() {
        if (evidence == STEREO) return STEREO;
        if (evidence == MONO && duplicateBlocks >= DUPLICATE_BLOCKS - 1) return MONO;
        return channels;
    }

    void confirmPacket() {
        channels = proposedStatus();
        duplicateBlocks = evidence == MONO ? Math.min(DUPLICATE_BLOCKS, duplicateBlocks + 1) : 0;
        evidence = CHECKING;
    }

    int offset() {
        return filled;
    }

    int remaining() {
        return format.samples - filled;
    }

    // AudioRecord counts individual samples. Never send a partial block or
    // use a block containing even one read from an unconfirmed route.
    boolean append(int count, boolean ready) {
        if (count <= 0 || count > remaining() || count % format.channels != 0)
            throw new IllegalStateException("Invalid capture length");
        routeReady &= ready;
        filled += count;
        return remaining() == 0;
    }

    void encode(boolean allowed, boolean automatic, int db) {
        if (remaining() != 0) throw new IllegalStateException("Incomplete capture block");
        filled = 0;
        boolean send = allowed && routeReady && !mixedRoute;
        routeReady = true;
        boolean measure = format.channels == 2 && routeId >= 0 && !mixedRoute;
        mixedRoute = false;
        if (!send) {
            silence();
            return;
        }
        if (pcm16 != null) {
            for (int i = 0; i < pcm16.length; i++) samples[i] = pcm16[i] / 32768f;
        }
        evidence = measure ? compareChannels() : CHECKING;
        if (format == Format.SCO_16) expandSco();
        if (format.channels == 1) {
            // Duplicate mono explicitly. Work backwards to keep input intact.
            for (int i = FRAMES - 1; i >= 0; i--) {
                samples[2*i + 1] = samples[i];
                samples[2*i] = samples[i];
            }
        }
        gain.apply(samples, automatic, db);
        wire.rewind();
        wire.put(samples);
    }

    void silence() {
        Arrays.fill(packet, (byte)0);
        duplicateBlocks = 0;
        evidence = CHECKING;
        gain.reset();
        haveSco = false;
    }

    // Legacy SCO supplies only 80 samples per 10 ms. Interpolate to the
    // wire rate, carrying the last sample across consecutive live blocks.
    private void expandSco() {
        float end = samples[format.samples - 1];
        for (int i = format.samples - 1; i >= 0; i--) {
            float current = samples[i];
            float previous = i > 0 ? samples[i - 1] : haveSco ? lastSco : current;
            for (int j = 0; j < 6; j++)
                samples[6*i+j] = previous + (current-previous)*(j+1)/6;
        }
        lastSco = end;
        haveSco = true;
    }
}
