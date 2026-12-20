package local.airmic.phone;

import java.util.Arrays;

/** Exercise linked gain on full Float32 stereo blocks without audio hardware. */
public final class MicGainTest {
    private static void check(boolean ok, String detail) {
        if (!ok) throw new AssertionError(detail);
    }

    public static void main(String[] args) {
        MicGain gain = new MicGain();
        float[] frame = new float[960];
        for (int i = 0; i < frame.length; i++) frame[i] = (i - 480) * 1.0e-9f;
        float[] original = frame.clone();
        gain.apply(frame, false, 0);
        check(Arrays.equals(frame, original), "Zero gain lost quiet samples.");

        Arrays.fill(frame, .01f);
        gain.apply(frame, false, 12);
        check(Math.abs(gain.peak - .0398107) < 1e-6, "Manual gain did not match the selected dB.");
        gain.reset();
        for (int i = 0; i < 160; i++) {
            for (int j = 0; j < frame.length; j += 2) {
                frame[j] = -.003f;
                frame[j + 1] = .012f;
            }
            gain.apply(frame, true, 24);
            for (int j = 0; j < frame.length; j += 2)
                check(frame[j + 1] == -4 * frame[j], "Auto gain changed the stereo balance.");
        }
        check(gain.peak > .17f && gain.peak < .191f, "Quiet input should rise to the gain ceiling.");

        Arrays.fill(frame, 0);
        frame[0] = .5f;
        frame[1] = -1;
        gain.apply(frame, true, 24);
        check(frame[0] * -2 == frame[1] && frame[1] < -.91f && gain.peak <= .916f,
                "The louder right channel must limit both channels equally.");
        for (int i = 0; i < 100; i++) {
            Arrays.fill(frame, 0);
            gain.apply(frame, true, 24);
            check(gain.peak == 0, "Silence must stay silent.");
        }
        frame[0] = Float.NaN;
        frame[1] = Float.NEGATIVE_INFINITY;
        frame[2] = .125f;
        gain.apply(frame, false, 0);
        check(frame[0] == 0 && frame[1] == 0 && gain.peak == .125f, "Bad samples poisoned the meter.");
        System.out.println("PASS: Float32 unity, manual and linked automatic gain, limiter and silence.");
    }
}
