package local.airmic.phone;

import java.util.Arrays;

/** Audio-only tests run on the host JDK without Android permissions. */
public final class MicGainTest {
    private static void check(boolean ok, String detail) {
        if (!ok) throw new AssertionError(detail);
    }

    public static void main(String[] args) {
        MicGain gain = new MicGain();
        short[] frame = new short[480];
        for (int i = 0; i < frame.length; i++) frame[i] = (short)(i * 193);
        short[] original = frame.clone();
        gain.apply(frame, frame.length, false, 0);
        check(Arrays.equals(frame, original), "Standard mode must preserve all PCM samples.");
        Arrays.fill(frame, (short) 400);
        gain.apply(frame, frame.length, false, 12);
        check(gain.peak == 1592, "Manual gain must apply the selected decibels.");
        gain.reset();
        for (int i = 0; i < 160; i++) {
            Arrays.fill(frame, (short) 400);
            gain.apply(frame, frame.length, true, 24);
        }
        check(gain.peak > 5800 && gain.peak < 6350, "Quiet input should rise to the gain ceiling.");
        System.out.println("Quiet test, input 400, output " + gain.peak);
        Arrays.fill(frame, (short) 0);
        frame[0] = Short.MIN_VALUE;
        frame[1] = Short.MAX_VALUE;
        gain.apply(frame, frame.length, true, 24);
        check(frame[0] == -30000 && frame[1] > 29000 && gain.peak == 30000,
                "Limiter must catch sudden peaks without wraparound.");
        for (int i = 0; i < 100; i++) {
            Arrays.fill(frame, (short) 0);
            gain.apply(frame, frame.length, true, 24);
            check(gain.peak == 0, "Silence must stay silent.");
        }
        gain.reset();
        Arrays.fill(frame, (short) 15);
        gain.apply(frame, 80, true, 6);
        check(frame[0] == 30 && frame[79] == 30 && frame[80] == 15,
                "A partial block must only modify the valid samples.");
        for (int i = 0; i < 80; i++) frame[i] = (short)(i * 6);
        check(MicGain.expandSco(frame, 80) == 480 && frame[5] == 0 &&
                frame[6] == 1 && frame[479] == 474, "Bluetooth frame expansion failed");
        System.out.println("PASS: bypass, manual gain, automatic level, limiter, silence, partial blocks.");
    }
}
