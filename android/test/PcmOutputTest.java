package local.airmic.phone;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import static local.airmic.phone.StudioPcm.CHECKING;
import static local.airmic.phone.StudioPcm.MONO;
import static local.airmic.phone.StudioPcm.STEREO;

/** Verify the bytes seen by a receiver, including changes within one TLS stream. */
public final class PcmOutputTest {
    private static void check(boolean ok, String detail) {
        if (!ok) throw new AssertionError(detail);
    }

    private static byte[] block(float left, float right) {
        ByteBuffer b = ByteBuffer.allocate(3840).order(ByteOrder.LITTLE_ENDIAN);
        for (int i = 0; i < 480; i++) b.putFloat(left).putFloat(right);
        return b.array();
    }

    private static byte[] send(byte[] block, int mode, int bits) throws IOException {
        ByteArrayOutputStream sink = new ByteArrayOutputStream();
        new PcmOutput(sink, () -> mode, () -> bits).write(block);
        return sink.toByteArray();
    }

    private static void header(byte[] frame, int mode, int bits) {
        int samples = mode == MONO ? 480 : 960;
        check(frame.length == 1 + samples * (bits / 8), "Incorrect PCM payload length.");
        check(frame[0] == (bits / 8) * 16 + mode, "Incorrect channel or depth header.");
    }

    private static void formats() throws IOException {
        for (int bits : new int[]{16, 24, 32}) {
            for (int mode : new int[]{CHECKING, MONO, STEREO}) {
                byte[] audio = block(.25f, mode == MONO ? .25f : -.5f);
                byte[] before = audio.clone();
                byte[] frame = send(audio, mode, bits);
                check(Arrays.equals(audio, before), "Sending changed the capture block.");
                header(frame, mode, bits);
                ByteBuffer data = ByteBuffer.wrap(frame).order(ByteOrder.LITTLE_ENDIAN);
                data.get();
                for (int i = 0; data.hasRemaining(); i++) {
                    float expected = mode == MONO || (i & 1) == 0 ? .25f : -.5f;
                    if (bits == 32) check(data.getFloat() == expected, "Wrong Float32 channel.");
                    if (bits == 16) check(data.getShort() == expected * 32768, "Wrong PCM16 channel.");
                    if (bits == 24) {
                        int value = Short.toUnsignedInt(data.getShort()) + (data.get() << 16);
                        check(value == expected * 8388608, "Wrong PCM24 channel.");
                    }
                }
                // Checking and stereo still send two channels for exact silence.
                byte[] zero = send(new byte[3840], mode, bits);
                header(zero, mode, bits);
                for (int i = 1; i < zero.length; i++) check(zero[i] == 0, "Startup silence changed.");
            }
        }
    }

    private static void integerEdges() throws IOException {
        for (int bits : new int[]{16, 24}) {
            int scale = bits == 16 ? 32768 : 8388608;
            float[] values = {-1, 1, -2, 2, 0, -0f, .5f / scale, -1.75f / scale, 2.25f / scale,
                    -1f / scale, Float.NaN, Float.POSITIVE_INFINITY, Float.NEGATIVE_INFINITY};
            int[] expected = {-scale, scale - 1, -scale, scale - 1, 0, 0, 1, -2, 2, -1, 0, 0, 0};
            ByteBuffer input = ByteBuffer.allocate(3840).order(ByteOrder.LITTLE_ENDIAN);
            for (float value : values) input.putFloat(value);
            byte[] frame = send(input.array(), STEREO, bits);
            header(frame, STEREO, bits);
            int offset = 1;
            for (int sample : expected) {
                for (int shift = 0; shift < bits; shift += 8)
                    check(frame[offset++] == (byte)(sample >> shift), "Wrong signed PCM edge sample.");
            }
        }
    }

    private static void preserveDifferences() throws IOException {
        byte[] raw = block(1e-8f, 1e-8f);
        ByteBuffer samples = ByteBuffer.wrap(raw).order(ByteOrder.LITTLE_ENDIAN);
        samples.putFloat(3836, Math.nextUp(1e-8f));
        for (int bits : new int[]{16, 24, 32}) {
            byte[] frame = send(raw, MONO, bits);
            header(frame, PcmOutput.MONO_FULL, bits);
            if (bits == 32) check(Arrays.equals(raw, Arrays.copyOfRange(frame, 1, frame.length)),
                    "The first distinct quiet sample was lost.");
        }
        samples.putFloat(3836, -.25f);
        for (int bits : new int[]{16, 24, 32}) {
            byte[] expected = send(raw, STEREO, bits);
            expected[0] = (byte)(((bits / 8) << 4) | PcmOutput.MONO_FULL);
            check(Arrays.equals(expected, send(raw, MONO, bits)), "The final right sample was dropped.");
        }
        byte[] offset = new byte[3850];
        System.arraycopy(raw, 0, offset, 7, raw.length);
        ByteArrayOutputStream sink = new ByteArrayOutputStream();
        new PcmOutput(sink, () -> MONO, () -> 32).write(offset, 7, raw.length);
        check(Arrays.equals(send(raw, MONO, 32), sink.toByteArray()), "Offset capture changed.");
    }

    private static void switching() throws IOException {
        ByteArrayOutputStream sink = new ByteArrayOutputStream();
        int[] status = {STEREO, MONO, MONO, CHECKING, STEREO};
        int[] depth = {32, 16, 24, 32, 24};
        int[] index = {0, 0};
        PcmOutput output = new PcmOutput(sink, () -> status[index[0]++], () -> depth[index[1]++]);
        byte[] stereo = block(.5f, -.125f);
        byte[] silence = new byte[3840];
        byte[][] blocks = {stereo, silence, block(.25f, .25f), silence, stereo};
        ByteArrayOutputStream expected = new ByteArrayOutputStream();
        for (int i = 0; i < blocks.length; i++) {
            output.write(blocks[i]);
            expected.write(send(blocks[i], status[i], depth[i]));
        }
        check(index[0] == 5 && index[1] == 5, "Controls must be sampled once per packet.");
        check(Arrays.equals(expected.toByteArray(), sink.toByteArray()),
                "Changing depth or mute leaked stale audio into the next frame.");
    }

    private static void lateMute() throws IOException {
        SessionControls controls = new SessionControls();
        ByteArrayOutputStream sink = new ByteArrayOutputStream();
        int before = controls.revision();
        PcmOutput output = new PcmOutput(sink, () -> STEREO, () -> {
            // Complete an entire mute cycle while the packet is being packed.
            controls.applyMute(controls.muteAction());
            controls.applyMute(controls.muteAction());
            return 16;
        }, controls::canSend);
        check(!output.writeCaptured(block(.5f, -.25f), before, MONO), "Stale block survived mute.");
        check(Arrays.equals(sink.toByteArray(), new byte[]{(byte)0xa2}), "Muted audio leaked.");
        sink.reset();
        output = new PcmOutput(sink, () -> MONO, () -> 16, controls::canSend);
        output.write(new byte[3840]);
        check(Arrays.equals(sink.toByteArray(), new byte[]{(byte)0xa1}), "Missing route reset.");
        sink.reset();
        float quiet = 0x1.0p-17f;
        check(output.writeCaptured(block(quiet, quiet), controls.revision(), MONO), "Quiet frame lost.");
        header(sink.toByteArray(), MONO, 16);
    }

    private static void recorderBoundary() throws IOException {
        SessionControls controls = new SessionControls();
        int opened = controls.revision();
        ByteArrayOutputStream sink = new ByteArrayOutputStream();
        StudioPcm audio = new StudioPcm(StudioPcm.Format.STEREO_FLOAT);
        audio.setRoute(1);
        for (int i = 0; i < 20; i++) {
            Arrays.fill(audio.samples, .125f);
            audio.append(960, true);
            audio.encode(true, false, 0);
            if (i < 19) audio.confirmPacket();
        }
        check(audio.channelStatus() == CHECKING && audio.proposedStatus() == MONO,
                "Channel change must remain tentative.");
        PcmOutput out = new PcmOutput(sink, audio::channelStatus, () -> {
            controls.applyMute(controls.muteAction());
            return 16;
        }, controls::canSend);
        if (out.writeCaptured(audio.packet, opened, audio.proposedStatus())) audio.confirmPacket();
        else audio.silence();
        check(audio.channelStatus() == CHECKING && Arrays.equals(sink.toByteArray(), new byte[]{(byte)0xa0}),
                "Rejected block committed a channel change.");
        check(!controls.needsFreshRecorder(opened), "Reopened the recorder during mute.");
        controls.applyMute(controls.muteAction());
        check(controls.needsFreshRecorder(opened), "Buffered muted samples survived a quick mute cycle.");
        sink.reset();
        out = new PcmOutput(sink, () -> STEREO, () -> 24, controls::canSend);
        check(!out.writeCaptured(block(.75f, .5f), opened, STEREO), "Old recorder backlog escaped.");
        check(out.writeCaptured(block(.125f, .25f), controls.revision(), STEREO), "New recorder was muted.");
        byte[] sent = sink.toByteArray();
        check(sent.length == 2882 && (sent[0] & 255) == 0xb2 && sent[1] == 0x32,
                "Resume must send reset before fresh audio.");
    }

    private static void failures() throws IOException {
        ByteArrayOutputStream sink = new ByteArrayOutputStream();
        for (int[] args : new int[][]{{3, 32, 3840}, {0, 8, 3840}, {2, 16, 3839}, {1, 24, 3841}}) {
            try {
                new PcmOutput(sink, () -> args[0], () -> args[1]).write(new byte[args[2]]);
                throw new AssertionError("Invalid packet accepted.");
            } catch (IOException expected) { }
        }
        check(sink.size() == 0, "An invalid packet wrote a partial frame.");
        OutputStream broken = new OutputStream() {
            @Override public void write(int value) throws IOException { throw new IOException("closed"); }
        };
        try {
            new PcmOutput(broken, () -> CHECKING, () -> 32).write(new byte[3840]);
            throw new AssertionError("TLS failure was swallowed.");
        } catch (IOException expected) { }
    }

    public static void main(String[] args) throws Exception {
        formats();
        integerEdges();
        preserveDifferences();
        switching();
        lateMute();
        recorderBoundary();
        failures();
        System.out.println("PASS: framed PCM16, PCM24, Float32, mono safety, mute and live format changes.");
    }
}
