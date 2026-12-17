package local.airmic.phone;

/** Level one audio block at a time, before sending it to the PC. No Android dependencies. */
final class MicGain {
    // Older Bluetooth SCO inputs provide 80 samples for 10 ms. Interpolate
    // in place, backwards, so the PC still receives 480 samples per block.
    // The caller must reserve six output slots per valid input sample. Repeating
    // the first sample avoids reading before the buffer at each block boundary.
    // Upsampling keeps the stream clock consistent but cannot recover lost treble.
    static int expandSco(short[] data, int length) {
        for (int i = length - 1; i >= 0; i--) {
            int current = data[i];
            int previous = i == 0 ? current : data[i - 1];
            for (int j = 0; j < 6; j++)
                data[6*i+j] = (short)(previous + (current-previous)*(j+1)/6);
        }
        return length * 6;
    }
    private double scale = 1;
    private boolean fresh = true;
    private int hold;
    int peak, gainDb;

    void reset() {
        fresh = true;
        scale = 1;
        peak = gainDb = hold = 0;
    }

    void apply(short[] samples, int length, boolean auto, int db) {
        // AudioRecord can return a short read. Anything past length may still
        // contain data from the previous block and must stay out of the meter.
        int inputPeak = 0;
        for (int i = 0; i < length; i++)
            inputPeak = Math.max(inputPeak, Math.abs((int)samples[i]));

        // The original, unboosted setting is an exact bypass.
        if (db == 0) {
            reset();
            peak = inputPeak;
            return;
        }
        // Gain multiplies sample amplitude. A 6 dB increase roughly doubles it.
        double limit = Math.pow(10, db / 20.0);
        if (fresh) {
            // Start at about +12 dB for distant voices. Increase gradually.
            scale = auto ? Math.min(limit, 4) : limit;
            fresh = false;
        }
        double goal = limit;
        if (auto) {
            // Aim for speech peaks near -10 dBFS. Hold the level between
            // syllables instead of turning up background hiss during pauses.
            if (inputPeak < 60) goal = scale;
            else goal = Math.max(1, Math.min(limit, 10400.0 / inputPeak));
        }
        // These coefficients are per block. With 10 ms reads, 14 blocks hold
        // the reduced gain for about 140 ms. Revisit this timing if the block
        // size changes. Repeated short reads also shorten the hold.
        double next = scale;
        if (goal < scale) {
            next += (goal - scale) * (auto ? .40 : 1);
            hold = 14;
        } else if (hold > 0) {
            hold--;
        } else {
            next += (goal - scale) * (auto ? .025 : .15);
        }
        // Look at the whole 10 ms block before applying gain. Even a sudden
        // close sound cannot overflow a signed 16-bit sample. No extra buffer.
        // Cap both ends of the ramp so even its first sample fits. The limiter
        // also applies in manual mode and may briefly push actual gain below 0 dB.
        double safe = Math.min(limit, 30000.0 / Math.max(1, inputPeak));
        double start = Math.min(scale, safe);
        scale = Math.min(next, safe);
        if (next > safe) hold = 14;
        peak = 0;
        for (int i = 0; i < length; i++) {
            double multiplier = start + (scale - start) * (i + 1) / length;
            int sample = (int)Math.round(samples[i] * multiplier);
            samples[i] = (short)sample;
            peak = Math.max(peak, Math.abs(sample));
        }
        gainDb = (int)Math.round(20 * Math.log10(scale));
    }
}
