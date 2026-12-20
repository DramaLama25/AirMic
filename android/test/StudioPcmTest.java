package local.airmic.phone;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import local.airmic.phone.StudioPcm.Format;
import local.airmic.phone.StudioPcm.Probe;
import local.airmic.phone.StudioPcm.Probe.Result;
import static local.airmic.phone.StudioPcm.CHECKING;
import static local.airmic.phone.StudioPcm.MONO;
import static local.airmic.phone.StudioPcm.STEREO;

/** Host-side checks of the exact bytes written by the Studio Android sender. */
public final class StudioPcmTest {
    private static void check(boolean ok, String detail) {
        if (!ok) throw new AssertionError(detail);
    }

    private static float[] decode(StudioPcm audio) {
        check(audio.packet.length == 3840, "Expected 480 stereo Float32 frames.");
        float[] values = new float[960];
        ByteBuffer.wrap(audio.packet).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer().get(values);
        return values;
    }

    private static void stereo() {
        StudioPcm audio = new StudioPcm(Format.STEREO_FLOAT);
        float[] source = new float[960];
        for (int i = 0; i < 480; i++) {
            source[2*i] = (float)Math.sin(2 * Math.PI * i / 48) * 1e-6f;
            source[2*i + 1] = (float)Math.cos(2 * Math.PI * i / 32) * .75f;
        }
        for (int count : new int[]{2, 128, 830}) {
            System.arraycopy(source, audio.offset(), audio.samples, audio.offset(), count);
            boolean full = audio.append(count, true);
            check(full == (count == 830), "A partial read started or delayed the wire block.");
        }
        audio.encode(true, false, 0);
        check(Arrays.equals(source, decode(audio)), "Lost precision or changed stereo ordering.");
        check(audio.offset() == 0 && audio.remaining() == 960, "Next read offset is wrong.");

        audio.append(960, true);
        audio.encode(false, true, 24);
        check(Arrays.equals(audio.packet, new byte[3840]), "Mute must send exact digital silence.");
        audio.append(100, false);
        audio.append(860, true);
        audio.encode(true, false, 0);
        check(Arrays.equals(audio.packet, new byte[3840]), "Partial unconfirmed route leaked audio.");
        audio.append(960, true);
        audio.encode(true, false, 0);
        check(Arrays.equals(source, decode(audio)), "First clean block after unmute was lost.");
        audio.silence();
        check(Arrays.equals(audio.packet, new byte[3840]), "Late mute failed to overwrite a packet.");
    }

    private static void fallbacks() {
        StudioPcm stereo = new StudioPcm(Format.STEREO_16);
        stereo.pcm16[0] = Short.MIN_VALUE;
        stereo.pcm16[1] = Short.MAX_VALUE;
        stereo.append(960, true);
        stereo.encode(true, false, 0);
        float[] pair = decode(stereo);
        check(pair[0] == -1f && pair[1] == 32767 / 32768f, "PCM16 conversion changed scale.");

        for (Format format : new Format[]{Format.MONO_FLOAT, Format.MONO_16}) {
            StudioPcm mono = new StudioPcm(format);
            check(mono.channelStatus() == MONO, "Single-channel recording should never need detection.");
            for (int i = 0; i < 480; i++) {
                if (format.floating) mono.samples[i] = i * 1e-9f;
                else mono.pcm16[i] = (short)i;
            }
            mono.append(480, true);
            mono.encode(true, false, 0);
            float[] values = decode(mono);
            for (int i = 0; i < 480; i++) {
                float expected = format.floating ? i * 1e-9f : i / 32768f;
                check(values[2*i] == expected && values[2*i+1] == expected, "Mono duplication failed.");
            }
        }

        StudioPcm sco = new StudioPcm(Format.SCO_16);
        check(sco.channelStatus() == MONO, "SCO is always mono.");
        for (int i = 0; i < 80; i++) sco.pcm16[i] = (short)(i * 6);
        sco.append(80, true);
        sco.encode(true, false, 0);
        float[] values = decode(sco);
        check(values[11] == 0 && values[12] == 1 / 32768f && values[959] == 474 / 32768f,
                "Legacy Bluetooth expansion failed.");
        Arrays.fill(sco.pcm16, (short)480);
        sco.append(80, true);
        sco.encode(true, false, 0);
        check(decode(sco)[0] == 475 / 32768f, "Bluetooth interpolation lost the previous endpoint.");
        sco.silence();
        Arrays.fill(sco.pcm16, (short)0);
        sco.append(80, true);
        sco.encode(true, false, 0);
        check(Arrays.equals(sco.packet, new byte[3840]), "Old Bluetooth audio survived mute.");
    }

    private static void block(StudioPcm audio, float left, float right, int gainDb) {
        for (int i = 0; i < audio.samples.length; i += 2) {
            audio.samples[i] = left;
            audio.samples[i + 1] = right;
        }
        audio.append(960, true);
        audio.encode(true, false, gainDb);
        audio.confirmPacket();
    }

    private static void duplicates(StudioPcm audio, int count) {
        for (int i = 0; i < count; i++) block(audio, .125f, .125f, 0);
    }

    private static void channelDetection() {
        StudioPcm audio = new StudioPcm(Format.STEREO_FLOAT);
        block(audio, .5f, -.5f, 0);
        check(audio.channelStatus() == CHECKING, "Missing route provided stereo evidence.");
        audio.setRoute(7);
        for (int i = 0; i < 30; i++) block(audio, 0, 0, 0);
        for (int i = 0; i < 30; i++) block(audio, .0001f, .0001f, 30);
        block(audio, .0001f, -.0001f, 30);
        check(audio.channelStatus() == CHECKING, "Silence or boosted quiet audio was classified.");
        for (float invalid : new float[]{Float.NaN, Float.POSITIVE_INFINITY, Float.NEGATIVE_INFINITY, 1.1f, -2f}) {
            for (int i = 0; i < 25; i++) {
                Arrays.fill(audio.samples, .125f);
                audio.samples[0] = -.125f;
                audio.samples[959] = invalid;
                audio.append(960, true);
                audio.encode(true, false, 0);
                audio.confirmPacket();
            }
            check(audio.channelStatus() == CHECKING, "An invalid block gave stereo evidence.");
        }
        for (int i = 0; i < 25; i++) block(audio, 1.01f, 1.01f, 0);
        check(audio.channelStatus() == CHECKING, "Invalid amplitudes gave duplicate evidence.");

        duplicates(audio, 19);
        block(audio, 0, 0, 0);
        duplicates(audio, 19);
        check(audio.channelStatus() == CHECKING, "Separate bursts were treated as sustained mono.");
        audio.append(960, true);
        audio.encode(true, false, 0);
        audio.silence();  // A mute arrived during encoding.
        audio.confirmPacket();
        duplicates(audio, 19);
        check(audio.channelStatus() == CHECKING, "A late mute contributed evidence.");
        duplicates(audio, 1);
        check(audio.channelStatus() == MONO, "200 ms of active duplicate samples should report mono.");
        check(decode(audio)[1] == .125f, "Detected mono changed the samples.");
        block(audio, 0, 0, 0);
        block(audio, .0001f, -.0001f, 0);
        check(audio.channelStatus() == MONO && decode(audio)[1] == -.0001f,
                "Quiet details were dropped or changed the confirmed mode.");

        Arrays.fill(audio.samples, .125f);
        audio.samples[959] = Math.nextUp(.125f);
        audio.append(960, true);
        audio.encode(true, false, 0);
        audio.confirmPacket();
        check(audio.channelStatus() == STEREO && decode(audio)[959] == Math.nextUp(.125f),
                "Even one differing active Float32 sample must restore stereo intact.");
        duplicates(audio, 19);
        check(audio.channelStatus() == STEREO, "A short mono passage displaced real stereo.");
        duplicates(audio, 1);
        check(audio.channelStatus() == MONO, "A sustained change back to mono went unnoticed.");
        block(audio, 0, .125f, 0);
        check(audio.channelStatus() == STEREO, "One active side was mistaken for mono.");
    }

    private static void channelRoutes() {
        StudioPcm audio = new StudioPcm(Format.STEREO_FLOAT);
        audio.setRoute(3);
        duplicates(audio, 20);
        audio.setRoute(3);
        check(audio.channelStatus() == MONO, "Repeated observations of the same route reset detection.");
        audio.append(200, true);
        audio.setRoute(4);
        check(audio.channelStatus() == CHECKING, "New device inherited the previous channel status.");
        audio.samples[201] = -.125f;
        audio.append(760, true);
        audio.encode(true, false, 0);
        audio.confirmPacket();
        check(audio.channelStatus() == CHECKING, "Mixed input block identified a new route.");
        check(Arrays.equals(audio.packet, new byte[3840]), "A mixed-route block leaked old samples.");
        audio.append(960, true);
        audio.encode(false, false, 0);
        audio.confirmPacket();
        audio.append(222, false);
        audio.append(738, true);
        audio.encode(true, false, 0);
        audio.confirmPacket();
        check(audio.channelStatus() == CHECKING, "Muted or unconfirmed audio provided evidence.");
        block(audio, .25f, -.25f, 0);
        check(audio.channelStatus() == STEREO, "Confirmed new input never reported stereo.");
        // A complete read can have finished on the old input just before
        // Android reported the new ID. Do not send it under the new label.
        Arrays.fill(audio.samples, .375f);
        audio.setRoute(6);
        audio.append(960, true);
        audio.encode(true, false, 0);
        audio.confirmPacket();
        check(Arrays.equals(audio.packet, new byte[3840]) && audio.channelStatus() == CHECKING,
                "A full old-route block escaped across a device change.");
        block(audio, .25f, -.25f, 0);
        check(audio.channelStatus() == STEREO, "New route failed to resume.");
        audio.setRoute(-1);
        duplicates(audio, 20);
        check(audio.channelStatus() == CHECKING, "An unreported route inherited or inferred channels.");
        audio.setRoute(4);
        duplicates(audio, 19);
        audio.setRoute(5);
        duplicates(audio, 1);
        check(audio.channelStatus() == CHECKING, "A new input inherited a partial mono run.");
        StudioPcm nextPreset = new StudioPcm(Format.STEREO_FLOAT);
        nextPreset.setRoute(5);
        duplicates(nextPreset, 19);
        check(nextPreset.channelStatus() == CHECKING, "New recorder inherited a previous preset's evidence.");

        StudioPcm pcm = new StudioPcm(Format.STEREO_16);
        pcm.setRoute(5);
        Arrays.fill(pcm.pcm16, (short)4096);
        for (int i = 0; i < 20; i++) {
            pcm.append(960, true);
            pcm.encode(true, true, 24);
            pcm.confirmPacket();
        }
        check(pcm.channelStatus() == MONO, "PCM16 duplicate detection failed.");
        pcm.pcm16[959]++;
        pcm.append(960, true);
        pcm.encode(true, false, 0);
        pcm.confirmPacket();
        check(pcm.channelStatus() == STEREO && decode(pcm)[959] == 4097 / 32768f,
                "A one-step PCM16 difference was lost.");
    }

    private static void negotiation() {
        Probe probe = new Probe(false, 48000, false, 0);
        check(probe.next(0) == Format.STEREO_FLOAT, "Unexpected first attempt.");
        check(probe.observe(5, 960, false) == Result.WAIT, "A pending route was accepted.");
        check(probe.observe(750, 960, false) == Result.RETRY, "Wrong initial route must expire.");
        check(probe.next(750) == Format.STEREO_16, "Stereo PCM16 fallback missing.");
        check(probe.observe(760, -3, false) == Result.RETRY, "Failed first read must retry.");
        check(probe.next(760) == Format.MONO_FLOAT, "Mono float fallback missing.");
        check(probe.observe(770, 0, false) == Result.WAIT, "No data yet should allow a retry.");
        check(probe.observe(780, 480, true) == Result.ACCEPT, "Ready mono input rejected.");
        check(probe.observe(8000, 480, true) == Result.ACCEPT, "Deadline stopped a working input.");
        check(probe.observe(8010, 480, false) == Result.STOP && probe.next(8010) == null,
                "A confirmed route changed silently to another input.");

        Probe live = new Probe(false, 48000, false, 0);
        live.next(0);
        check(live.observe(1, 960, true) == Result.ACCEPT && live.observe(2, 960, false) == Result.STOP
                && live.next(2) == null, "Confirmed route loss must stop even during startup.");
        Probe bt = new Probe(true, 48000, false, 0);
        check(bt.next(0) == Format.MONO_FLOAT && bt.observe(7500, 0, false) == Result.RETRY,
                "An empty Bluetooth input must time out.");
        check(bt.next(7500) == Format.MONO_16 && bt.observe(15000, 0, false) == Result.STOP
                && bt.next(15000) == null, "Each retry must share the same deadline.");
    }

    private static void monoCapture() {
        Probe mono = new Probe(false, 48000, true, 0);
        check(mono.next(0) == Format.MONO_FLOAT, "Explicit mono must open a single-channel recorder.");
        check(mono.observe(1500, 480, false) == Result.RETRY, "Wrong mono route was accepted.");
        check(mono.next(1500) == Format.MONO_16, "Mono PCM16 fallback missing.");
        check(mono.observe(1510, -1, false) == Result.RETRY && mono.next(1510) == null,
                "A failed mono request must never silently open stereo.");

        for (Format format : Format.candidates(false, 48000, true)) {
            check(format.channels == 1 && format.samples == 480, "Unexpected mono block size.");
            StudioPcm audio = new StudioPcm(format);
            if (format.floating) audio.samples[479] = 1e-8f;
            else audio.pcm16[479] = -16384;
            check(!audio.append(1, true) && audio.append(479, true), "Mono partial reads lost a sample.");
            audio.encode(true, false, 0);
            float[] values = decode(audio);
            check(values[958] == (format.floating ? 1e-8f : -0.5f) && values[958] == values[959],
                    "The final mono sample should reach both output channels.");
        }
        for (boolean selected : new boolean[]{true, false}) {
            for (Format format : Format.candidates(true, 48000, selected))
                check(format.channels == 1, "Bluetooth should always request mono.");
            check(Format.candidates(true, 8000, selected)[0] == Format.SCO_16,
                    "Legacy Bluetooth must use 8 kHz.");
        }
    }

    private static void setupSilence() throws Exception {
        CountDownLatch sent = new CountDownLatch(3);
        ByteArrayOutputStream sink = new ByteArrayOutputStream() {
            @Override public synchronized void write(byte[] block, int offset, int length) {
                super.write(block, offset, length);
                sent.countDown();
            }
        };
        try (StudioPcm.StartupSilence silence = new StudioPcm.StartupSilence(sink,
                () -> { throw new AssertionError("Unexpected write failure"); })) {
            check(sent.await(2, TimeUnit.SECONDS), "No keepalive during setup.");
        }
        byte[] data = sink.toByteArray();
        check(data.length >= 3 * 3840 && data.length % 3840 == 0 && Arrays.equals(data, new byte[data.length]),
                "Setup must send only complete zero blocks.");
        CountDownLatch failed = new CountDownLatch(1);
        OutputStream broken = new OutputStream() {
            @Override public void write(int value) throws IOException { throw new IOException("closed"); }
        };
        try (StudioPcm.StartupSilence silence = new StudioPcm.StartupSilence(broken, failed::countDown)) {
            check(failed.await(2, TimeUnit.SECONDS), "Broken setup socket was ignored.");
        }
    }

    public static void main(String[] args) throws Exception {
        stereo();
        fallbacks();
        channelDetection();
        channelRoutes();
        negotiation();
        monoCapture();
        setupSilence();
        System.out.println("PASS: bounded format retries, confirmed route loss and startup silence.");
        System.out.println("PASS: stereo wire format, partial reads, mute, route checks, explicit mono and mono fallbacks.");
        System.out.println("PASS: automatic channel detection, route changes and lossless stereo restoration.");
    }
}
