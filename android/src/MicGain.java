package local.airmic.phone;

/** One gain envelope for both channels preserves the stereo image. */
final class MicGain {
    private double scale = 1;
    private boolean fresh = true;
    private int hold;
    float peak;
    int gainDb;

    void reset() {
        fresh = true;
        scale = 1;
        peak = 0;
        gainDb = hold = 0;
    }

    /** Process one full block of interleaved Float32 stereo at 48 kHz. */
    void apply(float[] samples, boolean auto, int db) {
        float inputPeak = 0;
        for (int i = 0; i < samples.length; i++) {
            // A vendor returning invalid data must not poison the gain state.
            if (!Float.isFinite(samples[i])) samples[i] = 0;
            inputPeak = Math.max(inputPeak, Math.abs(samples[i]));
        }

        // Zero gain preserves every finite sample, including values that
        // would disappear in an intermediate 16-bit conversion.
        if (db == 0) {
            reset();
            peak = inputPeak;
            return;
        }
        double limit = Math.pow(10, db / 20.0);
        if (fresh) {
            scale = auto ? Math.min(limit, 4) : limit;
            fresh = false;
        }
        double goal = limit;
        if (auto) {
            // Aim for speech peaks near -10 dBFS. Hold the level between
            // syllables instead of turning up background hiss during pauses.
            if (inputPeak < .00183) goal = scale;
            else goal = Math.max(1, Math.min(limit, .3174 / inputPeak));
        }
        // Each block lasts 10 ms, so the hold below lasts about 140 ms.
        double next = scale;
        if (goal < scale) {
            next += (goal - scale) * (auto ? .40 : 1);
            hold = 14;
        } else if (hold > 0) {
            hold--;
        } else {
            next += (goal - scale) * (auto ? .025 : .15);
        }
        // Use the louder channel to cap both ends of the ramp. Even its
        // first frame has some headroom if a sudden peak arrives on one side.
        double safe = inputPeak == 0 ? limit : Math.min(limit, .9155 / inputPeak);
        double start = Math.min(scale, safe);
        scale = Math.min(next, safe);
        if (next > safe) hold = 14;
        peak = 0;
        for (int i = 0; i < samples.length; i += 2) {
            double multiplier = start + (scale - start) * (i + 2) / samples.length;
            samples[i] *= multiplier;
            samples[i + 1] *= multiplier;
            peak = Math.max(peak, Math.max(Math.abs(samples[i]), Math.abs(samples[i + 1])));
        }
        gainDb = (int)Math.round(20 * Math.log10(scale));
    }
}
